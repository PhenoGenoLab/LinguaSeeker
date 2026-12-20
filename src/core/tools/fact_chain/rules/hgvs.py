"""HGVS rule: structural parsing of nucleotide and protein variant expressions.

The rule is purely syntactic. ``syntax_valid=True`` means the expression follows
HGVS grammar; it says nothing about biological validity, which needs a reference
sequence check (deferred to the standardization layer). When the optional
``hgvs`` package is installed it is used as an additional parser; the built-in
grammar keeps the rule offline-capable.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

TRANSCRIPT_PATTERN = re.compile(r"\b(?P<accession>N[MRCG]_\d{6,}(?:\.\d+)?)")
GENE_PREFIX_PATTERN = re.compile(r"(?<![A-Za-z0-9])(?P<gene>[A-Z][A-Z0-9]{1,7})\s*:\s*$")

# c. tokens are found permissively and then validated structurally, so a typo is
# reported as ``syntax_valid=False`` instead of being silently dropped.
C_TOKEN_PATTERN = re.compile(
    r"\bc\.\s*(?P<body>"
    r"(?:[-*]?\d+(?:[+-]\d+)?(?:\s*_\s*[-*]?\d+(?:[+-]\d+)?)?|[?=])"
    r"(?:\s*(?:[ACGTN]\s*>\s*[ACGTN]|delins\s*[ACGTN]+|del[ACGTN]*|dup[ACGTN]*|ins[ACGTN]+|inv|con[ACGTN]+|=|\?))?"
    r")"
)
P_TOKEN_PATTERN = re.compile(r"\bp\.\s*(?P<body>\(=\)|[?=]|[\w*>._\-]+)")

_C_BODY_PATTERN = re.compile(
    r"^(?:"
    r"[?=]"
    r"|[-*]\d+(?:[+-]\d+)?"
    r"|\d+(?:[+-]\d+)?(?:_[-*]?\d+(?:[+-]\d+)?)?"
    r")(?:"
    r"[ACGTN]>[ACGTN]"
    r"|delins[ACGTN]+"
    r"|del[ACGTN]*"
    r"|dup[ACGTN]*"
    r"|ins[ACGTN]+"
    r"|inv"
    r"|con[ACGTN]+"
    r"|="
    r")?$"
)
_P_BODY_PATTERN = re.compile(
    r"^(?:"
    r"\(=\)|[?=]"
    r"|(?:[A-Z][a-z]{2}|\*|Ter)\d+"
    r"(?:(?:[A-Z][a-z]{2}|\*|Ter)\d*|=|fs\*?\d*|del(?:ins)?[A-Za-z]*|dup[A-Za-z]*|ins[A-Za-z]*|ext(?:Ter)?\d+)*"
    r"(?:_(?:[A-Z][a-z]{2}|\*|Ter)\d*(?:[A-Z][a-z]{2}|\*|Ter)?)?"
    r")$"
)

# Separators tolerated between an accession/gene and the expression it labels.
_BINDING_GAP = re.compile(r"^[\s:(,;\[]*$")


@dataclass(frozen=True)
class HGVSCandidate:
    """One variant expression found in the text."""

    raw: str
    hgvs_c: str | None
    hgvs_p: str | None
    transcript: str | None
    gene: str | None
    syntax_valid: bool
    span: tuple[int, int]
    # Exact spans of the written tokens, so callers can quote the source verbatim.
    hgvs_c_span: tuple[int, int] | None = None
    hgvs_p_span: tuple[int, int] | None = None


def _normalise(body: str) -> str:
    return re.sub(r"\s+", "", body)


def _optional_library_check(hgvs_c: str) -> bool | None:
    """Return the ``hgvs`` package verdict, or ``None`` when it is not installed."""
    try:
        from hgvs.parser import Parser  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        Parser().parse_c(hgvs_c)
    except Exception:  # noqa: BLE001 - any parser error means "not parseable"
        return False
    return True


_OPERATIONS = (">", "del", "dup", "ins", "inv", "con", "=")


def _has_operation(body: str) -> bool:
    """True when the body states what happened, not just a position."""
    return any(operation in body for operation in _OPERATIONS)


def _candidates_from_c_tokens(text: str) -> list[tuple[int, int, str, bool]]:
    found: list[tuple[int, int, str, bool]] = []
    for match in C_TOKEN_PATTERN.finditer(text):
        body = _normalise(match.group("body"))
        if not body:
            continue
        expression = f"c.{body}"
        valid = bool(_C_BODY_PATTERN.match(body)) and _has_operation(body)
        if valid:
            library = _optional_library_check(expression)
            if library is False:
                valid = False
        found.append((match.start(), match.end(), expression, valid))
    return found


def _p_tokens(text: str) -> list[tuple[int, int, str, bool]]:
    found: list[tuple[int, int, str, bool]] = []
    for match in P_TOKEN_PATTERN.finditer(text):
        body = _normalise(match.group("body"))
        if not body:
            continue
        found.append((match.start(), match.end(), f"p.{body}", bool(_P_BODY_PATTERN.match(body))))
    return found


def _nearest_prefix(pattern: re.Pattern[str], text: str, start: int, *, max_gap: int = 40) -> re.Match[str] | None:
    """Return the closest match of ``pattern`` that ends just before ``start``."""
    best: re.Match[str] | None = None
    for match in pattern.finditer(text, 0, start):
        if start - match.end() > max_gap:
            continue
        if not _BINDING_GAP.match(text[match.end() : start]):
            continue
        best = match
    return best


def _gene_prefix(text: str, offset: int) -> str | None:
    """Return ``GENE`` when ``offset`` is preceded by ``GENE:`` (or ``GENE:(``)."""
    match = GENE_PREFIX_PATTERN.search(text[:offset])
    return match.group("gene") if match else None


def extract_hgvs_candidates(text: str) -> list[HGVSCandidate]:
    """Extract every HGVS expression in ``text`` with its transcript and gene."""
    c_tokens = _candidates_from_c_tokens(text)
    p_tokens = _p_tokens(text)
    candidates: list[HGVSCandidate] = []
    consumed_p: set[int] = set()

    for index, (start, end, expression, valid) in enumerate(c_tokens):
        transcript_match = _nearest_prefix(TRANSCRIPT_PATTERN, text, start)
        transcript = transcript_match.group("accession") if transcript_match else None
        anchor = transcript_match.start() if transcript_match else start
        gene = _gene_prefix(text, anchor)

        protein: str | None = None
        protein_valid = True
        raw_end = end
        limit = c_tokens[index + 1][0] if index + 1 < len(c_tokens) else len(text)
        for p_index, (p_start, p_end, p_expression, p_valid) in enumerate(p_tokens):
            if p_index in consumed_p or p_start < end or p_start > limit:
                continue
            if not _BINDING_GAP.match(text[end:p_start]):
                continue
            bearing_end = p_end + 1 if text[p_end : p_end + 1] == ")" else p_end
            protein, protein_valid, raw_end = p_expression, p_valid, bearing_end
            consumed_p.add(p_index)
            break

        candidates.append(
            HGVSCandidate(
                raw=text[start:raw_end].strip(),
                hgvs_c=expression,
                hgvs_p=protein,
                transcript=transcript,
                gene=gene,
                syntax_valid=valid and protein_valid,
                span=(start, raw_end),
                hgvs_c_span=(start, end),
                hgvs_p_span=(raw_end - len(protein), raw_end) if protein is not None else None,
            )
        )

    # Protein-only mentions still carry variant information (e.g. "p.Arg1436Trp").
    for p_index, (p_start, p_end, p_expression, p_valid) in enumerate(p_tokens):
        if p_index in consumed_p:
            continue
        transcript_match = _nearest_prefix(TRANSCRIPT_PATTERN, text, p_start)
        transcript = transcript_match.group("accession") if transcript_match else None
        anchor = transcript_match.start() if transcript_match else p_start
        candidates.append(
            HGVSCandidate(
                raw=text[p_start : p_end + 1 if text[p_end : p_end + 1] == ")" else p_end].strip(),
                hgvs_c=None,
                hgvs_p=p_expression,
                transcript=transcript,
                gene=_gene_prefix(text, anchor),
                syntax_valid=p_valid,
                span=(p_start, p_end),
                hgvs_p_span=(p_start, p_end),
            )
        )
    candidates.sort(key=lambda candidate: candidate.span[0])
    return candidates


__all__ = [
    "C_TOKEN_PATTERN",
    "GENE_PREFIX_PATTERN",
    "HGVSCandidate",
    "P_TOKEN_PATTERN",
    "TRANSCRIPT_PATTERN",
    "extract_hgvs_candidates",
]
