"""Read store: timeline/conflict rows become typed views for the API."""

from __future__ import annotations

import pytest

from src.core.tools.fact_chain.events.event_builder import ClinicalEvent, ClinicalEventType
from src.core.tools.fact_chain.events.timeline_builder import EventRelation, TemporalRelation, Timeline
from src.core.tools.fact_chain.contracts import TimeExpression
from src.core.tools.fact_chain.validation.conflict_detector import ConflictType, SourceConflict
from src.core.tools.fact_chain.validation.conflict_detector import ConflictClaim
from src.dao.postgresql.fact_chain.conflicts import SourceConflictRepository
from src.dao.postgresql.fact_chain.events import ClinicalEventRepository
from src.dao.postgresql.fact_chain.read_store import PostgresFactChainReadStore


@pytest.mark.asyncio
async def test_read_store_maps_timeline_and_conflicts(db_engine_and_factory) -> None:
    session_factory = db_engine_and_factory
    timeline = Timeline(
        events=(
            ClinicalEvent(
                event_id="E-1",
                event_type=ClinicalEventType.ADMISSION,
                subject_id="patient-1",
                fact_ids=("F-1",),
                time=TimeExpression(type="absolute", value="2021-03"),
                description="ADMISSION: 48 anos",
            ),
            ClinicalEvent(
                event_id="E-2",
                event_type=ClinicalEventType.CLINICAL_WORSENING,
                subject_id="patient-1",
                fact_ids=("F-2",),
                time=TimeExpression(type="relative", value="P2W", anchor_event_id="E-1"),
            ),
        ),
        relations=(EventRelation("E-2", "E-1", TemporalRelation.AFTER),),
    )
    conflicts = (
        SourceConflict(
            conflict_id="C-1",
            document_id="doc-1",
            conflict_type=ConflictType.SAME_FIELD_DIFFERENT_VALUE,
            claims=(
                ConflictClaim(
                    "F-1", "B.treatment", "transplante pulmonar", "quote a", (0, 10), "positive", "current_case"
                ),
                ConflictClaim("F-2", "B.treatment", "transplante hepatico", "quote b", (20, 30), "negative", "unknown"),
            ),
        ),
    )

    async with session_factory() as session:
        await ClinicalEventRepository(session).replace_document_timeline("doc-1", timeline, pipeline_version="1.0.0")
        await SourceConflictRepository(session).upsert_conflicts(conflicts, pipeline_version="1.0.0")
        await session.commit()

    store = PostgresFactChainReadStore(session_factory)
    view = await store.get_timeline("doc-1")
    stored_conflicts = await store.get_conflicts("doc-1", status="unresolved")

    assert [event.event_id for event in view.events] == ["E-1", "E-2"]
    assert view.events[1].time_type == "relative"
    assert view.events[1].anchor_event_id == "E-1"
    assert view.relations[0].relation_type == "AFTER"
    assert len(stored_conflicts) == 1
    assert stored_conflicts[0].claims[1].span == (20, 30)
    assert stored_conflicts[0].claims[0].scope == "current_case"


@pytest.mark.asyncio
async def test_read_store_returns_empty_views_for_unknown_documents(db_engine_and_factory) -> None:
    store = PostgresFactChainReadStore(db_engine_and_factory)

    assert (await store.get_timeline("nope")).events == ()
    assert await store.get_conflicts("nope") == ()


@pytest.mark.asyncio
async def test_writer_persists_timeline_and_conflicts(db_engine_and_factory) -> None:
    from src.dao.postgresql.fact_chain.writer import PostgresFactChainWriter

    timeline = Timeline(
        events=(
            ClinicalEvent(
                event_id="E-1",
                event_type=ClinicalEventType.ADMISSION,
                subject_id="patient-1",
                fact_ids=("F-1",),
                time=TimeExpression(type="absolute", value="2021-03"),
            ),
        ),
    )
    conflicts = (
        SourceConflict(
            conflict_id="C-1",
            document_id="doc-1",
            conflict_type=ConflictType.SAME_FIELD_DIFFERENT_VALUE,
            claims=(ConflictClaim("F-1", "B.treatment", "a", "q", (0, 1), "positive", "current_case"),),
        ),
    )
    writer = PostgresFactChainWriter(db_engine_and_factory, pipeline_version="1.0.0")

    await writer.save_timeline(document_id="doc-1", timeline=timeline, conflicts=conflicts)
    await writer.save_timeline(document_id="doc-1", timeline=timeline, conflicts=conflicts)

    store = PostgresFactChainReadStore(db_engine_and_factory)
    view = await store.get_timeline("doc-1")
    stored_conflicts = await store.get_conflicts("doc-1")
    assert [event.event_id for event in view.events] == ["E-1"]
    assert [conflict.conflict_id for conflict in stored_conflicts] == ["C-1"]
