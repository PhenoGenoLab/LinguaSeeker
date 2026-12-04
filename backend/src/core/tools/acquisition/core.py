"""Parse exact literature references and verify PDF front-page identity."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pymupdf

from .contracts import AcquisitionCandidate, IdentifierKind, LiteratureIdentifier

_PATTERNS: tuple[tuple[IdentifierKind, re.Pattern[str]], ...] = (
    ("pmcid", re.compile(
        r"(?:PMCID\s*:?\s*|https?://(?:(?:pmc|www)\.)?ncbi\.nlm\.nih\.gov/(?:pmc/)?articles/)?"
        r"(PMC[1-9][0-9]*)/?", re.I,
    )),
    ("pmid", re.compile(r"(?:PMID\s*:?\s*|https?://pubmed\.ncbi\.nlm\.nih\.gov/)?([1-9][0-9]{0,8})/?", re.I)),
    ("doi", re.compile(r"(?:DOI\s*:?\s*|https?://(?:dx\.)?doi\.org/)?(10\.[0-9]{4,9}/[^\s\"'?#]+)", re.I)),
)


def parse_identifier(value: str) -> LiteratureIdentifier | None:
    """Recognize whole identifiers, not identifiers mentioned within a topic."""
    for kind, pattern in _PATTERNS:
        if match := pattern.fullmatch(value.strip()):
            text = match[1]
            return LiteratureIdentifier(kind=kind, value=text.upper() if kind == "pmcid" else text.lower())
    return None


def candidate_from_row(provider: str, row: dict[str, object]) -> AcquisitionCandidate:
    """Project only bibliographic identity, not arbitrary provider payloads."""
    ids = row.get("identifiers")
    ids = ids if isinstance(ids, dict) else {}
    title = row.get("title")
    if isinstance(title, list):
        title = title[0] if title else None

    article_ids = row.get("articleids")
    if isinstance(article_ids, list):
        aliases = {"pmcid": "pmc", "pmid": "pubmed"}
        ids = dict(ids)
        for entry in article_ids:
            if isinstance(entry, dict) and (parsed := parse_identifier(str(entry.get("value", "")))):
                if entry.get("idtype") in (parsed.kind, aliases.get(parsed.kind)):
                    ids.setdefault(parsed.kind, parsed.value)

    def identifier_value(kind: IdentifierKind) -> str | None:
        raw = row.get(kind) or row.get(kind.upper()) or ids.get(kind)
        if not raw and provider == "pubmed" and kind == "pmid":
            raw = row.get("uid")
        parsed = parse_identifier(str(raw)) if raw is not None else None
        return parsed.value if parsed and parsed.kind == kind else None

    return AcquisitionCandidate(
        provider=provider,
        title=title.strip() if isinstance(title, str) and title.strip() else None,
        doi=identifier_value("doi"),
        pmid=identifier_value("pmid"),
        pmcid=identifier_value("pmcid"),
    )


def _title_key(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold()))


def pdf_matches_title(path: Path, title: str) -> bool:
    """Require the resolved title on the front page or in the PDF title field."""
    expected = _title_key(title)
    if not expected:
        return False
    try:
        with pymupdf.open(path) as document:
            if not document.is_pdf or not len(document) or document.needs_pass:
                return False
            front = _title_key(document[0].get_text())
            metadata = _title_key((document.metadata or {}).get("title") or "")
    except (pymupdf.FileDataError, OSError):
        return False
    # Corrections can reproduce the original title verbatim.
    for prefix in ("correction", "erratum", "retraction", "publisher correction", "author correction"):
        if any(f" {prefix} {link}{expected} " in f" {front} " for link in ("", "to ", "note ", "note to ")):
            if not expected.startswith(f"{prefix} "):
                return False
    return metadata == expected or f" {expected} " in f" {front} "
