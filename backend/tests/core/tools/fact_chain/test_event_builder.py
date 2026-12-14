"""Clinical event construction, timeline ordering and persistence."""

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
from src.core.tools.fact_chain.events.event_builder import (
    ClinicalEvent,
    ClinicalEventType,
    EventBuilder,
    event_id_for,
)
from src.core.tools.fact_chain.events.timeline_builder import (
    TemporalRelation,
    TimelineBuilder,
)
from src.core.tools.fact_chain.contracts import TimeExpression
from src.dao.postgresql.fact_chain.events import ClinicalEventRepository


def make_fact(
    text: str,
    *,
    field_id: str,
    raw_value: str,
    quote: str,
    fact_suffix: str,
    subject_scope: SubjectScope = SubjectScope.CURRENT_CASE,
    subject_id: str = "patient-1",
) -> SourceFact:
    start = text.index(quote)
    return SourceFact(
        fact_id=f"F-{fact_suffix}",
        document_id="doc-1",
        source_hash=sha256_text(text),
        field_id=field_id,
        raw_value=raw_value,
        polarity=Polarity.POSITIVE,
        subject=Subject(status=SubjectStatus.KNOWN, subject_id=subject_id, scope=subject_scope),
        quote=quote,
        span_start=start,
        span_end=start + len(quote),
        window_id="w0000",
    )


CASE_TEXT = """Relato de Caso

Paciente de 48 anos, internada em março de 2021 com dispneia.
Em março de 2021, DLCO de 53% com padrão restritivo.
Diagnóstico de hipertensão arterial pulmonar em março de 2021.
Iniciou sildenafila em abril de 2021.
Em setembro de 2021, DLCO de 42% com piora clínica.
Seguimento em setembro de 2021 mostrou piora progressiva.
Nova avaliação em dezembro de 2021 manteve o seguimento.
"""


def case_facts(text: str = CASE_TEXT) -> list[SourceFact]:
    return [
        make_fact(
            text,
            field_id="B.age_at_presentation",
            raw_value="48 anos",
            quote="Paciente de 48 anos, internada em março de 2021 com dispneia.",
            fact_suffix="age",
        ),
        make_fact(
            text,
            field_id="B.functional_test_results",
            raw_value="53%",
            quote="Em março de 2021, DLCO de 53% com padrão restritivo.",
            fact_suffix="dlco1",
        ),
        make_fact(
            text,
            field_id="B.diagnosis",
            raw_value="hipertensão arterial pulmonar",
            quote="Diagnóstico de hipertensão arterial pulmonar em março de 2021.",
            fact_suffix="dx",
        ),
        make_fact(
            text,
            field_id="B.treatment",
            raw_value="sildenafila",
            quote="Iniciou sildenafila em abril de 2021.",
            fact_suffix="tx",
        ),
        make_fact(
            text,
            field_id="B.functional_test_results",
            raw_value="42%",
            quote="Em setembro de 2021, DLCO de 42% com piora clínica.",
            fact_suffix="dlco2",
        ),
        make_fact(
            text,
            field_id="B.followup",
            raw_value="piora progressiva",
            quote="Seguimento em setembro de 2021 mostrou piora progressiva.",
            fact_suffix="fu1",
        ),
        make_fact(
            text,
            field_id="B.followup",
            raw_value="dezembro de 2021",
            quote="Nova avaliação em dezembro de 2021 manteve o seguimento.",
            fact_suffix="fu2",
        ),
    ]


def test_event_builder_groups_facts_into_seven_distinct_nodes() -> None:
    events = EventBuilder().build(case_facts())

    assert len(events) == 7
    assert all(event.subject_id == "patient-1" for event in events)
    assert all(event.fact_ids for event in events)


def test_two_dlco_measurements_land_on_different_events() -> None:
    facts = case_facts()
    events = EventBuilder().build(facts)
    dlco_facts = [fact for fact in facts if fact.field_id == "B.functional_test_results"]

    hosting = [event for event in events if set(event.fact_ids) & {fact.fact_id for fact in dlco_facts}]

    assert len(hosting) == 2
    assert hosting[0].event_id != hosting[1].event_id
    assert all(event.time is not None for event in hosting)
    assert {event.time.value for event in hosting} == {"2021-03", "2021-09"}


def test_followup_direction_becomes_a_worsening_node() -> None:
    events = EventBuilder().build(case_facts())
    types = {event.event_type for event in events}

    assert ClinicalEventType.CLINICAL_WORSENING in types
    assert ClinicalEventType.TREATMENT_STARTED in types
    assert ClinicalEventType.DIAGNOSIS in types


def test_event_ids_are_stable_and_type_is_mapped_from_the_field() -> None:
    document_id = "doc-1"

    assert event_id_for(document_id, ClinicalEventType.DIAGNOSIS, "2021-03") == event_id_for(
        document_id, ClinicalEventType.DIAGNOSIS, "2021-03"
    )
    assert EventBuilder().build(case_facts()) == EventBuilder().build(case_facts())


def test_timeline_orders_dated_events_and_anchors_a_relative_one() -> None:
    events = [
        ClinicalEvent(
            event_id="E-1",
            event_type=ClinicalEventType.ADMISSION,
            subject_id="patient-1",
            fact_ids=("F-1",),
            time=TimeExpression(type="absolute", value="2021-03"),
        ),
        ClinicalEvent(
            event_id="E-2",
            event_type=ClinicalEventType.CLINICAL_WORSENING,
            subject_id="patient-1",
            fact_ids=("F-2",),
            time=TimeExpression(type="relative", value="P2W"),
        ),
    ]

    timeline = TimelineBuilder().build(events)

    relations = {
        (relation.source_event_id, relation.target_event_id, relation.relation) for relation in timeline.relations
    }
    assert ("E-2", "E-1", TemporalRelation.AFTER) in relations
    assert timeline.events[1].time is not None
    assert timeline.events[1].time.anchor_event_id == "E-1"


def test_timeline_states_before_only_between_calendar_events() -> None:
    timeline = TimelineBuilder().build(EventBuilder().build(case_facts()))
    before = [relation for relation in timeline.relations if relation.relation is TemporalRelation.BEFORE]

    assert before
    assert all(relation.source_event_id != relation.target_event_id for relation in before)


def test_timeline_keeps_untimed_events_without_relations() -> None:
    events = [
        ClinicalEvent(
            event_id="E-1",
            event_type=ClinicalEventType.DIAGNOSIS,
            subject_id="patient-1",
            fact_ids=("F-1",),
            time=None,
        )
    ]

    timeline = TimelineBuilder().build(events)

    assert timeline.events == tuple(events)
    assert timeline.relations == ()


@pytest_asyncio.fixture
async def repository(db_session):
    return ClinicalEventRepository(db_session)


@pytest.mark.asyncio
async def test_repository_replaces_a_documents_timeline_idempotently(repository, db_session) -> None:
    timeline = TimelineBuilder().build(EventBuilder().build(case_facts()))

    await repository.replace_document_timeline("doc-1", timeline, pipeline_version="1.0.0")
    await db_session.commit()
    first = await repository.get_events("doc-1")

    await repository.replace_document_timeline("doc-1", timeline, pipeline_version="1.0.0")
    await db_session.commit()
    second = await repository.get_events("doc-1")

    assert [row.event_id for row in first] == [row.event_id for row in second]
    assert len(second) == 7
    relations = await repository.get_relations([row.event_id for row in second])
    assert len(relations) == len(timeline.relations)


def test_different_subjects_never_share_an_event() -> None:
    text = "A paciente apresentou DLCO de 53% em março de 2021. Outro paciente de 42% em março de 2021."
    events = EventBuilder().build(
        [
            make_fact(
                text,
                field_id="B.functional_test_results",
                raw_value="53%",
                quote="A paciente apresentou DLCO de 53% em março de 2021.",
                fact_suffix="current",
            ),
            make_fact(
                text,
                field_id="B.functional_test_results",
                raw_value="42%",
                quote="Outro paciente de 42% em março de 2021.",
                fact_suffix="external",
                subject_scope=SubjectScope.EXTERNAL_CASE,
                subject_id="patient-2",
            ),
        ]
    )

    assert len(events) == 2
    assert {event.subject_id for event in events} == {"patient-1", "patient-2"}
    assert len({event.event_id for event in events}) == 2
