"""Evidence-anchor contracts: ``value_span`` and ``SubjectScope``."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    DocumentWindow,
    SourceDocument,
    Subject,
    SubjectScope,
    SubjectStatus,
    sha256_text,
)
from src.core.shared.tools.fact_chain.core import candidate_to_fact


def make_document(text: str) -> SourceDocument:
    return SourceDocument(
        document_id="doc-1",
        text=text,
        language="pt",
        source_hash=sha256_text(text),
    )


def make_window(text: str) -> DocumentWindow:
    return DocumentWindow(window_id=0, text=text, start_offset=0, end_offset=len(text))


def build_fact(text: str, *, raw_value: str, quote: str) -> object:
    return candidate_to_fact(
        {
            "field_id": "A.gene_symbol",
            "raw_value": raw_value,
            "polarity": "positive",
            "subject_status": "unknown",
            "subject_id": None,
            "quote": quote,
        },
        document=make_document(text),
        window=make_window(text),
        allowed_field_ids=ALLOWED_FIELD_IDS,
        registry_version="v1",
    )


def test_value_span_points_at_the_raw_value_inside_the_source() -> None:
    text = "Caso índice: o probando é portador de uma variante no gene ABCC8."
    fact = build_fact(text, raw_value="ABCC8", quote="o probando é portador de uma variante no gene ABCC8.")

    assert fact.value_span is not None
    start, end = fact.value_span
    assert text[start:end] == "ABCC8"
    assert fact.offset_unit == "unicode_codepoint"
    assert fact.span_start <= start < end <= fact.span_end


def test_repeated_value_keeps_value_span_empty() -> None:
    text = "ABCC8 foi encontrado. Confirmou-se o ABCC8."
    fact = build_fact(text, raw_value="ABCC8", quote=text)

    assert fact.value_span is None


def test_value_span_is_none_for_whitespace_only_differences() -> None:
    text = "A variante c. 4306C>T foi identificada."
    fact = build_fact(text, raw_value="c.4306C>T", quote=text)

    assert fact.value_span is None


def test_known_subject_accepts_a_scope() -> None:
    subject = Subject(status=SubjectStatus.KNOWN, subject_id="patient-1", scope=SubjectScope.CURRENT_CASE)

    assert subject.scope is SubjectScope.CURRENT_CASE


def test_unknown_subject_cannot_carry_a_scope() -> None:
    with pytest.raises(ValidationError, match="subject_unknown_with_scope"):
        Subject(status=SubjectStatus.UNKNOWN, scope=SubjectScope.COHORT)


def test_subject_defaults_to_unknown_scope() -> None:
    assert Subject(status=SubjectStatus.UNKNOWN).scope is SubjectScope.UNKNOWN


LEGACY_FACT_JSON = """{
  "fact_id": "F-0123456789abcdef",
  "document_id": "doc-1",
  "source_hash": "hash",
  "field_id": "A.gene_symbol",
  "raw_value": "ABCC8",
  "polarity": "positive",
  "subject": {"status": "known", "subject_id": "patient-1"},
  "quote": "gene ABCC8",
  "span_start": 10,
  "span_end": 19,
  "window_id": "w0000"
}"""


def test_persisted_v1_fact_still_loads_without_the_new_fields() -> None:
    """A fact written before M1 keeps its identity and gains only defaults."""
    from src.core.shared.tools.fact_chain.contracts import SourceFact

    fact = SourceFact.model_validate_json(LEGACY_FACT_JSON)

    assert fact.fact_id == "F-0123456789abcdef"
    assert fact.value_span is None
    assert fact.offset_unit == "unicode_codepoint"
    assert fact.subject.scope is SubjectScope.UNKNOWN
    assert fact.model_dump(mode="json")["value_span_start"] is None
