"""Persistence for clinical events and their relations."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.fact_chain.events.timeline_builder import Timeline
from src.dao.postgresql.models import ClinicalEventRecord, EventRelationRecord


class ClinicalEventRepository:
    """Write a document's timeline and read it back.

    Writing replaces the document's events wholesale: a re-run may drop or merge
    nodes, and a partial update would leave relations pointing at events that no
    longer exist.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace_document_timeline(self, document_id: str, timeline: Timeline, *, pipeline_version: str) -> None:
        """Replace every stored event and relation of one document."""
        existing = [
            row.event_id
            for row in (
                await self.session.execute(
                    select(ClinicalEventRecord).where(ClinicalEventRecord.document_id == document_id)
                )
            ).scalars()
        ]
        if existing:
            await self.session.execute(
                delete(EventRelationRecord).where(
                    EventRelationRecord.source_event_id.in_(existing)
                    | EventRelationRecord.target_event_id.in_(existing)
                )
            )
            await self.session.execute(
                delete(ClinicalEventRecord).where(ClinicalEventRecord.document_id == document_id)
            )
        for event in timeline.events:
            self.session.add(
                ClinicalEventRecord(
                    event_id=event.event_id,
                    document_id=document_id,
                    event_type=event.event_type.value,
                    subject_id=event.subject_id,
                    fact_ids=list(event.fact_ids),
                    time_type=event.time.type if event.time else None,
                    time_value=event.time.value if event.time else None,
                    anchor_event_id=event.time.anchor_event_id if event.time else None,
                    description=event.description,
                    pipeline_version=pipeline_version,
                )
            )
        await self.session.flush()
        for relation in timeline.relations:
            self.session.add(
                EventRelationRecord(
                    source_event_id=relation.source_event_id,
                    target_event_id=relation.target_event_id,
                    relation_type=relation.relation.value,
                )
            )
        await self.session.flush()

    async def get_events(self, document_id: str) -> list[ClinicalEventRecord]:
        """Return one document's events ordered by time value, then type."""
        statement = (
            select(ClinicalEventRecord)
            .where(ClinicalEventRecord.document_id == document_id)
            .order_by(ClinicalEventRecord.time_value, ClinicalEventRecord.event_type)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def get_relations(self, event_ids: Sequence[str]) -> list[EventRelationRecord]:
        """Return relations whose source is one of ``event_ids``."""
        if not event_ids:
            return []
        statement = select(EventRelationRecord).where(EventRelationRecord.source_event_id.in_(list(event_ids)))
        result = await self.session.execute(statement)
        return list(result.scalars().all())


__all__ = ["ClinicalEventRepository"]
