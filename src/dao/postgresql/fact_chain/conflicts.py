"""Persistence for detected source conflicts."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.fact_chain.validation.conflict_detector import SourceConflict
from src.dao.postgresql.models import SourceConflictRecord
from dataclasses import asdict


class SourceConflictRepository:
    """Upsert conflicts by id and read a document's unresolved ones."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_conflicts(
        self,
        conflicts: Sequence[SourceConflict],
        *,
        pipeline_version: str,
    ) -> None:
        """Insert new conflicts and refresh the claims of existing ones."""
        if not conflicts:
            return
        ids = [conflict.conflict_id for conflict in conflicts]
        rows = {
            row.conflict_id: row
            for row in (
                await self.session.execute(
                    select(SourceConflictRecord).where(SourceConflictRecord.conflict_id.in_(ids))
                )
            ).scalars()
        }
        for conflict in conflicts:
            claims = [asdict(claim) for claim in conflict.claims]
            row = rows.get(conflict.conflict_id)
            if row is None:
                self.session.add(
                    SourceConflictRecord(
                        conflict_id=conflict.conflict_id,
                        document_id=conflict.document_id,
                        conflict_type=conflict.conflict_type.value,
                        claims=claims,
                        status=conflict.status,
                        pipeline_version=pipeline_version,
                    )
                )
                continue
            row.conflict_type = conflict.conflict_type.value
            row.claims = claims
            row.pipeline_version = pipeline_version
        await self.session.flush()

    async def get_conflicts(self, document_id: str, *, status: str | None = None) -> list[SourceConflictRecord]:
        """Return one document's conflicts, optionally filtered by status."""
        statement = select(SourceConflictRecord).where(SourceConflictRecord.document_id == document_id)
        if status is not None:
            statement = statement.where(SourceConflictRecord.status == status)
        result = await self.session.execute(statement.order_by(SourceConflictRecord.conflict_type))
        return list(result.scalars().all())

    async def resolve(self, conflict_id: str, *, resolved_by: str) -> None:
        """Mark one conflict resolved by a named reviewer."""
        from datetime import datetime, timezone

        statement = select(SourceConflictRecord).where(SourceConflictRecord.conflict_id == conflict_id)
        row = (await self.session.execute(statement)).scalar_one_or_none()
        if row is None:
            raise ValueError(f"unknown conflict: {conflict_id}")
        row.status = "resolved"
        row.resolved_by = resolved_by
        row.resolved_at = datetime.now(timezone.utc)
        await self.session.flush()


__all__ = ["SourceConflictRepository"]
