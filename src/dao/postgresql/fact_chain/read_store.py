"""Read-only fact-chain store backed by PostgreSQL."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from sqlalchemy.ext.asyncio import AsyncSession

from src.dao.postgresql.fact_chain.conflicts import SourceConflictRepository
from src.dao.postgresql.fact_chain.events import ClinicalEventRepository
from src.ports.fact_chain import (
    ConflictClaimView,
    ConflictView,
    TimelineEventView,
    TimelineRelationView,
    TimelineView,
)


class PostgresFactChainReadStore:
    """Serve the Review-facing timeline and conflict views."""

    def __init__(self, session_factory: Callable[[], AbstractAsyncContextManager[AsyncSession]]) -> None:
        self._session_factory = session_factory

    async def get_timeline(self, document_id: str) -> TimelineView:
        """Return a document's events and the relations between them."""
        async with self._session_factory() as session:
            events = await ClinicalEventRepository(session).get_events(document_id)
            relations = await ClinicalEventRepository(session).get_relations([event.event_id for event in events])
        return TimelineView(
            document_id=document_id,
            events=tuple(
                TimelineEventView(
                    event_id=row.event_id,
                    event_type=row.event_type,
                    subject_id=row.subject_id,
                    fact_ids=tuple(row.fact_ids or ()),
                    time_type=row.time_type,
                    time_value=row.time_value,
                    anchor_event_id=row.anchor_event_id,
                    description=row.description,
                )
                for row in events
            ),
            relations=tuple(
                TimelineRelationView(
                    source_event_id=row.source_event_id,
                    target_event_id=row.target_event_id,
                    relation_type=row.relation_type,
                )
                for row in relations
            ),
        )

    async def get_conflicts(self, document_id: str, *, status: str | None = None) -> tuple[ConflictView, ...]:
        """Return a document's stored conflicts, optionally filtered by status."""
        async with self._session_factory() as session:
            rows = await SourceConflictRepository(session).get_conflicts(document_id, status=status)
        return tuple(
            ConflictView(
                conflict_id=row.conflict_id,
                document_id=row.document_id,
                conflict_type=row.conflict_type,
                status=row.status,
                resolved_by=row.resolved_by,
                resolved_at=row.resolved_at,
                claims=tuple(
                    ConflictClaimView(
                        fact_id=str(claim.get("fact_id", "")),
                        field_id=str(claim.get("field_id", "")),
                        raw_value=str(claim.get("raw_value", "")),
                        quote=str(claim.get("quote", "")),
                        span=tuple(claim.get("span") or (0, 0)),  # type: ignore[arg-type]
                        polarity=str(claim.get("polarity", "")),
                        scope=str(claim.get("scope", "")),
                    )
                    for claim in (row.claims or [])
                ),
            )
            for row in rows
        )


__all__ = ["PostgresFactChainReadStore"]
