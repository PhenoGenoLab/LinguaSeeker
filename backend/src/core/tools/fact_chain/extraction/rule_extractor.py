"""Rule extractor: aggregate every deterministic rule over document windows.

The extractor owns three decisions:

1. **What is a fact.** Rule hits become ``FactCandidate`` records with a
   sentence-level quote, the assertion (polarity/certainty) of that sentence and
   the subject scope the section implies.
2. **What the run accepts.** Each rule speaks the v2 field vocabulary; the
   extractor resolves it against the registry the run allows, so a v1 run keeps
   exactly the original six fields.
3. **Which windows the model may skip.** A window is skippable when its rules
   already cover the fields the registry asks for: bibliography sections always,
   rule-only registries whenever a fact was found, and mixed registries when the
   rules cover at least ``rule_density_threshold`` of the window's clinical
   sentences. The threshold is a named knob because it trades model coverage for
   call count; 0.6 was chosen so a window has to be mostly rule-shaped.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    DocumentWindow,
    SourceDocument,
)
from src.core.tools.fact_chain.contracts import (
    FactCandidate,
    RuleResult,
    resolve_field_id,
    rule_covered_fields,
)
from src.core.tools.fact_chain.rules.assertion import detect_assertion
from src.core.tools.fact_chain.rules.gene import HGNCIndex, builtin_hgnc_index, match_gene
from src.core.tools.fact_chain.rules.hgvs import extract_hgvs_candidates
from src.core.tools.fact_chain.rules.medication import extract_medications
from src.core.tools.fact_chain.rules.numeric import extract_numeric_facts
from src.core.tools.fact_chain.rules.subject import (
    CURRENT_CASE_ID,
    assign_subject_scope,
    heading_scope,
)
from src.core.tools.fact_chain.validation.evidence_validator import validate_evidence, validate_span
from src.core.tools.fact_chain.validation.value_validator import validate_value
from src.core.shared.tools.fact_chain.contracts import SubjectScope

# ASCII terminators only split when whitespace follows, so "NM_000352.6" and
# "48.5 mg" stay one sentence; CJK terminators never need a space after them.
_SENTENCE_BOUNDARY = re.compile(r"(?<=[。！？])|(?<=[.!?])\s+|\n+")
_ALPHABETIC = re.compile(r"[^\W\d_]{2,}")
_MARKUP_PREFIX = re.compile(r"^[#>*\-\s]+")
MAX_QUOTE_CHARS = 400
QUOTE_CONTEXT_CHARS = 120

BIBLIOGRAPHY_HEADINGS: tuple[str, ...] = (
    "referências",
    "referencias",
    "references",
    "bibliografia",
    "bibliography",
    "literatura citada",
    "agradecimentos",
    "acknowledgements",
    "acknowledgments",
    "financiamento",
    "funding",
    "conflito de interesses",
    "conflict of interest",
)
SECTION_HEADINGS: tuple[str, ...] = (
    "relato de caso",
    "relato do caso",
    "caso clínico",
    "caso clinico",
    "descrição do caso",
    "descricao do caso",
    "apresentação do caso",
    "apresentacao do caso",
    "case report",
    "case presentation",
    "clinical case",
    "introdução",
    "introducao",
    "introduction",
    "discussão",
    "discussao",
    "discussion",
    "métodos",
    "metodos",
    "methods",
    "resultados",
    "results",
    "conclusão",
    "conclusao",
    "conclusion",
    "considerações finais",
    "consideracoes finais",
    "abstract",
    "resumo",
) + BIBLIOGRAPHY_HEADINGS


@dataclass(frozen=True)
class SentenceSpan:
    """One sentence and its window-local offsets."""

    start: int
    end: int
    text: str


@dataclass(frozen=True)
class _Hit:
    """Internal rule hit before quote/assertion/subject resolution."""

    field_id: str
    raw_value: str
    span: tuple[int, int]
    rule_id: str


def split_sentences(text: str) -> list[SentenceSpan]:
    """Split ``text`` into trimmed sentences with offsets."""
    spans: list[SentenceSpan] = []
    cursor = 0
    for match in _SENTENCE_BOUNDARY.finditer(text):
        _append_sentence(spans, text, cursor, match.start())
        cursor = match.end()
    _append_sentence(spans, text, cursor, len(text))
    return spans


def _append_sentence(spans: list[SentenceSpan], text: str, start: int, end: int) -> None:
    raw = text[start:end]
    stripped = raw.strip()
    if not stripped:
        return
    offset = start + raw.index(stripped[0])
    spans.append(SentenceSpan(start=offset, end=offset + len(stripped), text=stripped))


def sentence_at(sentences: list[SentenceSpan], position: int) -> SentenceSpan | None:
    """Return the sentence containing ``position`` (or the one just before)."""
    previous: SentenceSpan | None = None
    for sentence in sentences:
        if sentence.start <= position < sentence.end:
            return sentence
        if sentence.end <= position:
            previous = sentence
        else:
            break
    return previous or (sentences[0] if sentences else None)


def section_heading(text: str, position: int) -> str | None:
    """Nearest heading line above ``position``, if the line looks like one."""
    head = text[:position]
    for line in reversed(head.splitlines()):
        candidate = _MARKUP_PREFIX.sub("", line).strip().rstrip(":").strip()
        if not candidate or len(candidate) > 80:
            continue
        lowered = candidate.lower()
        if any(lowered == heading or lowered.startswith(f"{heading} ") for heading in SECTION_HEADINGS):
            return candidate
    return None


def _clip_quote(sentence: SentenceSpan, span: tuple[int, int]) -> str:
    text = sentence.text
    if len(text) <= MAX_QUOTE_CHARS:
        return text
    relative_start = span[0] - sentence.start
    relative_end = span[1] - sentence.start
    left = max(0, relative_start - QUOTE_CONTEXT_CHARS)
    right = min(len(text), relative_end + QUOTE_CONTEXT_CHARS)
    start = text.rfind(" ", 0, left) + 1 if left > 0 else 0
    stop = text.find(" ", right)
    if stop < 0:
        stop = len(text)
    return text[start:stop].strip()


class RuleExtractor:
    """Deterministic extraction over a document's windows."""

    def __init__(
        self,
        *,
        hgnc_index: HGNCIndex | None = None,
        allowed_field_ids: tuple[str, ...] = ALLOWED_FIELD_IDS,
        rule_density_threshold: float = 0.6,
        short_circuit: bool = False,
    ) -> None:
        self._hgnc_index = hgnc_index if hgnc_index is not None else builtin_hgnc_index()
        self._allowed_field_ids = allowed_field_ids
        self._density_threshold = rule_density_threshold
        self._short_circuit = short_circuit

    @property
    def llm_only_fields(self) -> tuple[str, ...]:
        """Allowed fields no rule can produce, in registry vocabulary."""
        covered = rule_covered_fields(self._allowed_field_ids)
        return tuple(field for field in self._allowed_field_ids if field not in covered)

    def extract(
        self,
        document: SourceDocument,
        windows: list[DocumentWindow],
        blocks: list[dict[str, object]] | None = None,
    ) -> RuleResult:
        """Extract candidates per window and decide which windows need the model.

        Args:
            document: The frozen source document.
            windows: Planned windows, in reading order.
            blocks: Optional parsed blocks; accepted for call-site symmetry with
                the persisted anchors and not needed for extraction today.
        """
        candidates: list[FactCandidate] = []
        skipped: list[int] = []
        pending: list[int] = []
        matches_by_rule: dict[str, int] = {}
        for window in windows:
            window_candidates = self._extract_window(document, window)
            for candidate in window_candidates:
                matches_by_rule[candidate.rule_id or candidate.extractor] = (
                    matches_by_rule.get(candidate.rule_id or candidate.extractor, 0) + 1
                )
            candidates.extend(window_candidates)
            if self._window_is_covered(window, window_candidates):
                skipped.append(window.window_id)
            else:
                pending.append(window.window_id)
        return RuleResult(
            candidates=tuple(candidates),
            skipped_windows=tuple(skipped),
            pending_windows=tuple(pending),
            matches_by_rule=matches_by_rule,
        )

    def _extract_window(self, document: SourceDocument, window: DocumentWindow) -> list[FactCandidate]:
        sentences = split_sentences(window.text)
        if not sentences:
            return []
        hits = self._rule_hits(window.text)
        candidates: list[FactCandidate] = []
        seen: set[tuple[str, str, int]] = set()
        for hit in hits:
            field_id = resolve_field_id(hit.field_id, self._allowed_field_ids)
            if field_id is None:
                continue
            if validate_value(field_id, hit.raw_value):
                continue
            sentence = sentence_at(sentences, hit.span[0])
            if sentence is None:
                continue
            quote = _clip_quote(sentence, hit.span)
            if validate_span({"span": hit.span}, window_length=len(window.text)):
                continue
            candidate_dict: dict[str, object] = {
                "field_id": field_id,
                "raw_value": hit.raw_value,
                "quote": quote,
                "span": hit.span,
            }
            if validate_evidence(candidate_dict, document=document, window=window):
                continue
            key = (field_id, hit.raw_value, hit.span[0])
            if key in seen:
                continue
            seen.add(key)
            assertion = detect_assertion(sentence.text, (hit.span[0] - sentence.start, hit.span[1] - sentence.start))
            heading = section_heading(window.text, sentence.start)
            assignment = assign_subject_scope(
                sentence.text,
                heading,
                [CURRENT_CASE_ID] if heading_scope(heading) is SubjectScope.CURRENT_CASE else None,
            )
            candidates.append(
                FactCandidate(
                    field_id=field_id,
                    raw_value=hit.raw_value,
                    polarity=assertion.polarity,
                    subject_scope=assignment.scope.value,
                    subject_id=assignment.subject_id,
                    quote=quote,
                    extractor=f"rule:{hit.rule_id}",
                    window_id=window.window_id,
                    rule_id=hit.rule_id,
                    certainty=assertion.certainty,
                    span=hit.span,
                )
            )
        return candidates

    def _rule_hits(self, text: str) -> list[_Hit]:
        hits: list[_Hit] = []
        for gene in match_gene(text, self._hgnc_index):
            # The written token is the fact's value; the approved symbol is the
            # index's confirmation, not a rewrite of the source.
            hits.append(_Hit("A.gene_symbol", text[gene.span[0] : gene.span[1]], gene.span, "gene"))
        for hgvs in extract_hgvs_candidates(text):
            # A malformed expression is not a fact: the model may still describe
            # it, but a truncated ``c.4306`` would enter evidence as a variant.
            if not hgvs.syntax_valid:
                continue
            if hgvs.hgvs_c is not None and hgvs.hgvs_c_span is not None:
                raw = text[hgvs.hgvs_c_span[0] : hgvs.hgvs_c_span[1]]
                hits.append(_Hit("A.variant_hgvs_c", raw, hgvs.hgvs_c_span, "hgvs"))
            if hgvs.hgvs_p is not None and hgvs.hgvs_p_span is not None:
                raw = text[hgvs.hgvs_p_span[0] : hgvs.hgvs_p_span[1]]
                hits.append(_Hit("A.variant_hgvs_p", raw, hgvs.hgvs_p_span, "hgvs"))
        for numeric in extract_numeric_facts(text):
            hits.append(_Hit(numeric.field_id, numeric.raw_value, numeric.span, "numeric"))
        for medication in extract_medications(text):
            hits.append(_Hit("B.treatment", medication.name, medication.span, "medication"))
        hits.sort(key=lambda hit: (hit.span[0], hit.span[1]))
        return hits

    def _window_is_covered(
        self,
        window: DocumentWindow,
        candidates: list[FactCandidate],
    ) -> bool:
        """Decide whether the model can be skipped for this window.

        Three independent cases skip a call: a window that lies wholly inside a
        bibliography section (it holds no clinical facts), a registry whose fields
        the rules already cover, and — only when ``short_circuit`` is on — a
        window whose rules cover enough of its clinical sentences.
        """
        sentences = split_sentences(window.text)
        if not candidates:
            tail = section_heading(window.text, len(window.text))
            return _is_bibliography(tail)
        first_span = candidates[0].span or (0, 0)
        if _is_bibliography(section_heading(window.text, first_span[0])):
            return True
        if not self.llm_only_fields:
            return True
        if not self._short_circuit:
            return False
        clinical = [sentence for sentence in sentences if _ALPHABETIC.search(sentence.text)]
        if not clinical:
            return False
        covered = sum(
            1
            for sentence in clinical
            if any(
                candidate.span is not None and candidate.span[0] < sentence.end and sentence.start < candidate.span[1]
                for candidate in candidates
            )
        )
        return covered / len(clinical) >= self._density_threshold


def _is_bibliography(heading: str | None) -> bool:
    return heading is not None and heading.lower().rstrip(":").strip() in BIBLIOGRAPHY_HEADINGS


__all__ = [
    "BIBLIOGRAPHY_HEADINGS",
    "MAX_QUOTE_CHARS",
    "RuleExtractor",
    "SECTION_HEADINGS",
    "SentenceSpan",
    "section_heading",
    "sentence_at",
    "split_sentences",
]
