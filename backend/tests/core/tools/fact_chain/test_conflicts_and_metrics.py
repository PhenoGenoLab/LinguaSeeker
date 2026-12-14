"""Conflict detection, conflict persistence and evaluation metrics."""

from __future__ import annotations

import pytest
import pytest_asyncio

from src.core.shared.tools.fact_chain.contracts import (
    Polarity,
    SourceFact,
    Subject,
    SubjectScope,
    SubjectStatus,
    sha256_text,
)
from src.core.tools.fact_chain.events.event_builder import ClinicalEvent, ClinicalEventType
from src.core.tools.fact_chain.contracts import TimeExpression
from src.core.tools.fact_chain.evaluation.metrics import GoldFact, compute_metrics
from src.core.tools.fact_chain.validation.conflict_detector import (
    ConflictDetector,
    ConflictType,
)
from src.dao.postgresql.fact_chain.conflicts import SourceConflictRepository


def make_fact(
    text: str,
    *,
    field_id: str,
    raw_value: str,
    quote: str,
    suffix: str,
    polarity: Polarity = Polarity.POSITIVE,
    scope: SubjectScope = SubjectScope.CURRENT_CASE,
) -> SourceFact:
    start = text.index(quote)
    return SourceFact(
        fact_id=f"F-{suffix}",
        document_id="doc-1",
        source_hash=sha256_text(text),
        field_id=field_id,
        raw_value=raw_value,
        polarity=polarity,
        subject=Subject(status=SubjectStatus.KNOWN, subject_id="patient-1", scope=scope),
        quote=quote,
        span_start=start,
        span_end=start + len(quote),
        window_id="w0000",
    )


TRANSPLANT_TEXT = """Relato de Caso

O paciente foi encaminhado para transplante pulmonar em março de 2021.

Discussão

O paciente foi encaminhado para transplante hepático em março de 2021.
"""


def transplant_facts() -> tuple[str, list[SourceFact]]:
    text = TRANSPLANT_TEXT
    facts = [
        make_fact(
            text,
            field_id="B.treatment",
            raw_value="transplante pulmonar",
            quote="O paciente foi encaminhado para transplante pulmonar em março de 2021.",
            suffix="lung",
        ),
        make_fact(
            text,
            field_id="B.treatment",
            raw_value="transplante hepático",
            quote="O paciente foi encaminhado para transplante hepático em março de 2021.",
            suffix="liver",
            scope=SubjectScope.GENERAL_BACKGROUND,
        ),
    ]
    return text, facts


def test_lung_versus_liver_transplant_is_a_value_conflict() -> None:
    _, facts = transplant_facts()

    conflicts = ConflictDetector().detect(facts)

    assert len(conflicts) == 1
    assert conflicts[0].conflict_type is ConflictType.SECTION_CONTRADICTION
    assert {claim.raw_value for claim in conflicts[0].claims} == {"transplante pulmonar", "transplante hepático"}
    assert conflicts[0].status == "unresolved"


def test_table_value_versus_prose_is_a_table_mismatch() -> None:
    text = """Relato de Caso

A DLCO foi de 53% em março de 2021.

| DLCO | 42% | março de 2021 |
"""
    facts = [
        make_fact(
            text,
            field_id="B.functional_test_results",
            raw_value="53%",
            quote="A DLCO foi de 53% em março de 2021.",
            suffix="prose",
        ),
        make_fact(
            text,
            field_id="B.functional_test_results",
            raw_value="42%",
            quote="| DLCO | 42% | março de 2021 |",
            suffix="table",
        ),
    ]

    conflicts = ConflictDetector().detect(facts)

    assert [conflict.conflict_type for conflict in conflicts] == [ConflictType.TABLE_TEXT_MISMATCH]


def test_two_timed_measurements_are_not_a_conflict() -> None:
    text = """Em março de 2021, DLCO de 53%.

Em setembro de 2021, DLCO de 42%.
"""
    facts = [
        make_fact(
            text,
            field_id="B.functional_test_results",
            raw_value="53%",
            quote="Em março de 2021, DLCO de 53%.",
            suffix="march",
        ),
        make_fact(
            text,
            field_id="B.functional_test_results",
            raw_value="42%",
            quote="Em setembro de 2021, DLCO de 42%.",
            suffix="september",
        ),
    ]

    assert ConflictDetector().detect(facts) == []


def test_asserted_and_negated_same_value_is_a_certainty_conflict() -> None:
    text = "ABCC8 foi identificado. Não foi identificado ABCC8."
    facts = [
        make_fact(
            text, field_id="A.gene_symbol", raw_value="ABCC8", quote="ABCC8 foi identificado.", suffix="positive"
        ),
        make_fact(
            text,
            field_id="A.gene_symbol",
            raw_value="ABCC8",
            quote="Não foi identificado ABCC8.",
            suffix="negative",
            polarity=Polarity.NEGATIVE,
        ),
    ]

    conflicts = ConflictDetector().detect(facts)

    assert [conflict.conflict_type for conflict in conflicts] == [ConflictType.CERTAINTY_CONFLICT]


def test_backwards_dates_are_a_temporal_conflict() -> None:
    text = "Em dezembro de 2021 houve piora. Em março de 2021 houve o diagnóstico."
    facts = [
        make_fact(
            text, field_id="B.followup", raw_value="piora", quote="Em dezembro de 2021 houve piora.", suffix="late"
        ),
        make_fact(
            text,
            field_id="B.diagnosis",
            raw_value="diagnóstico",
            quote="Em março de 2021 houve o diagnóstico.",
            suffix="early",
        ),
    ]
    events = [
        ClinicalEvent(
            event_id="E-late",
            event_type=ClinicalEventType.FOLLOWUP,
            subject_id="patient-1",
            fact_ids=("F-late",),
            time=TimeExpression(type="absolute", value="2021-12"),
        ),
        ClinicalEvent(
            event_id="E-early",
            event_type=ClinicalEventType.DIAGNOSIS,
            subject_id="patient-1",
            fact_ids=("F-early",),
            time=TimeExpression(type="absolute", value="2021-03"),
        ),
    ]

    conflicts = ConflictDetector().detect(facts, events)

    assert [conflict.conflict_type for conflict in conflicts] == [ConflictType.TEMPORAL_ORDER_CONFLICT]


@pytest_asyncio.fixture
async def conflict_repository(db_session):
    return SourceConflictRepository(db_session)


@pytest.mark.asyncio
async def test_conflicts_persist_and_resolve(conflict_repository, db_session) -> None:
    _, facts = transplant_facts()
    conflicts = ConflictDetector().detect(facts)

    await conflict_repository.upsert_conflicts(conflicts, pipeline_version="1.0.0")
    await db_session.commit()
    stored = await conflict_repository.get_conflicts("doc-1", status="unresolved")

    assert len(stored) == 1
    assert len(stored[0].claims) == 2
    assert stored[0].pipeline_version == "1.0.0"

    await conflict_repository.resolve(stored[0].conflict_id, resolved_by="reviewer-1")
    await db_session.commit()

    assert await conflict_repository.get_conflicts("doc-1", status="unresolved") == []
    resolved = await conflict_repository.get_conflicts("doc-1", status="resolved")
    assert resolved[0].resolved_by == "reviewer-1"
    assert resolved[0].resolved_at is not None


def test_metrics_report_counts_and_ignores_unmatched_gold() -> None:
    text = "Paciente de 48 anos. Variante c.4306C>T no gene ABCC8."
    predicted = [
        make_fact(
            text, field_id="B.age_at_presentation", raw_value="48 anos", quote="Paciente de 48 anos.", suffix="age"
        ),
        make_fact(
            text,
            field_id="A.variant_hgvs_c",
            raw_value="c.4306C>T",
            quote="Variante c.4306C>T no gene ABCC8.",
            suffix="hgvs",
        ),
    ]
    predicted[0] = predicted[0].model_copy(update={"value_span_start": 9, "value_span_end": 16})
    text_index = text.index("Paciente de 48 anos.")
    gold = [
        GoldFact(
            field_id="B.age_at_presentation",
            raw_value="48 anos",
            quote="Paciente de 48 anos.",
            span=(text_index, text_index + 18),
            subject_id="patient-1",
        ),
        GoldFact(
            field_id="A.variant_hgvs_c",
            raw_value="c.4306C>T",
            quote="c.4306C>T",
            span=(text_index, text_index + 9),
            subject_id="patient-1",
        ),
    ]

    report = compute_metrics(
        predicted,
        gold,
        events=[],
        conflicts=[],
        expected_conflicts=0,
        normalized_pairs=[("HGNC:59", "HGNC:59"), (None, "HP:0001252")],
        provider_calls=4,
        documents=2,
        latency_seconds=10.0,
    )

    assert report.value("field_accuracy") == 1.0
    assert report.value("negation_accuracy") == 1.0
    assert report.value("normalization_accuracy") == 0.5
    assert report.value("llm_calls_per_document") == 2.0
    assert report.value("processing_latency_seconds") == 10.0
    age_span = next(metric for metric in report.metrics if metric.name == "mention_span_accuracy")
    assert age_span.denominator == 2.0


def test_conflict_recall_is_capped_by_the_gold_count() -> None:
    _, facts = transplant_facts()
    conflicts = ConflictDetector().detect(facts)

    report = compute_metrics([], [], conflicts=conflicts, expected_conflicts=1)

    assert report.value("conflict_detection_recall") == 1.0
    assert report.value("field_accuracy") == 0.0
