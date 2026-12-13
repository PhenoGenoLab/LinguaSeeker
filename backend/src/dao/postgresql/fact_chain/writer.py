"""Persist a document's derived timeline and conflicts in one transaction."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.fact_chain.events.timeline_builder import Timeline
from src.core.tools.fact_chain.validation.conflict_detector import SourceConflict
from src.dao.postgresql.fact_chain.conflicts import SourceConflictRepository
from src.dao.postgresql.fact_chain.events import ClinicalEventRepository


class PostgresFactChainWriter:
    """Write timeline + conflicts atomically so Review never sees half a picture."""

    def __init__(
        self,
        session_factory: Callable[[], AbstractAsyncContextManager[AsyncSession]],
        *,
        pipeline_version: str,
    ) -> None:
        self._session_factory = session_factory
        self._pipeline_version = pipeline_version

    async def save_timeline(
        self,
        *,
        document_id: str,
        timeline: Timeline,
        conflicts: Sequence[SourceConflict],
    ) -> None:
        """Replace the document's timeline and upsert its conflicts."""
        async with self._session_factory() as session:
            await ClinicalEventRepository(session).replace_document_timeline(
                document_id,
                timeline,
                pipeline_version=self._pipeline_version,
            )
            await SourceConflictRepository(session).upsert_conflicts(
                conflicts,
                pipeline_version=self._pipeline_version,
            )
            await session.commit()


__all__ = ["PostgresFactChainWriter"]
