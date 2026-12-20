"""Persistence and lookup for the terminology cache."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.dao.postgresql.models import SourceDocument, TerminologyCacheEntry


@dataclass(frozen=True)
class CachedMapping:
    """One stored standardization outcome."""

    source_text: str
    language: str
    entity_type: str
    ontology_id: str | None
    canonical_label: str | None
    mapping_method: str
    mapping_status: str
    unmapped_reason: str | None = None
    ontology_version: str | None = None


class TerminologyCacheRepository:
    """Upsert mappings by ``(source_text, language, entity_type)``.

    The write path is a read-modify-write rather than ``ON CONFLICT`` so the same
    code runs on PostgreSQL and on the SQLite unit-test database.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_mappings(self, mappings: Sequence[CachedMapping]) -> None:
        """Insert new mappings and refresh changed ones."""
        if not mappings:
            return
        keys = {(mapping.source_text, mapping.language, mapping.entity_type) for mapping in mappings}
        existing_statement = select(TerminologyCacheEntry).where(
            TerminologyCacheEntry.source_text.in_([key[0] for key in keys])
        )
        rows = {
            (row.source_text, row.language, row.entity_type): row
            for row in (await self.session.execute(existing_statement)).scalars()
        }
        for mapping in mappings:
            row = rows.get((mapping.source_text, mapping.language, mapping.entity_type))
            if row is None:
                self.session.add(
                    TerminologyCacheEntry(
                        source_text=mapping.source_text,
                        language=mapping.language,
                        entity_type=mapping.entity_type,
                        ontology_id=mapping.ontology_id,
                        canonical_label=mapping.canonical_label,
                        mapping_method=mapping.mapping_method,
                        mapping_status=mapping.mapping_status,
                        unmapped_reason=mapping.unmapped_reason,
                        ontology_version=mapping.ontology_version,
                    )
                )
                continue
            row.ontology_id = mapping.ontology_id
            row.canonical_label = mapping.canonical_label
            row.mapping_method = mapping.mapping_method
            row.mapping_status = mapping.mapping_status
            row.unmapped_reason = mapping.unmapped_reason
            row.ontology_version = mapping.ontology_version
        await self.session.flush()

    async def get_mapping(self, source_text: str, *, language: str, entity_type: str) -> CachedMapping | None:
        """Return the stored mapping for one key, if any."""
        statement = select(TerminologyCacheEntry).where(
            TerminologyCacheEntry.source_text == source_text,
            TerminologyCacheEntry.language == language,
            TerminologyCacheEntry.entity_type == entity_type,
        )
        row = (await self.session.execute(statement)).scalar_one_or_none()
        if row is None:
            return None
        return CachedMapping(
            source_text=row.source_text,
            language=row.language,
            entity_type=row.entity_type,
            ontology_id=row.ontology_id,
            canonical_label=row.canonical_label,
            mapping_method=row.mapping_method,
            mapping_status=row.mapping_status,
            unmapped_reason=row.unmapped_reason,
            ontology_version=row.ontology_version,
        )

    async def document_language(self, source_document_id: str) -> str:
        """Language recorded for a source document, or ``"unknown"`` when absent."""
        try:
            document_id = UUID(source_document_id)
        except ValueError:
            return "unknown"
        statement = select(SourceDocument.source_language).where(SourceDocument.source_document_id == document_id)
        language = (await self.session.execute(statement)).scalar_one_or_none()
        return language or "unknown"

    async def unmapped_mappings(self, unreason: str | None = None) -> list[CachedMapping]:
        """Return cached misses, optionally filtered by triage reason."""
        statement = select(TerminologyCacheEntry).where(TerminologyCacheEntry.mapping_status == "unmapped")
        if unreason is not None:
            statement = statement.where(TerminologyCacheEntry.unmapped_reason == unreason)
        rows = (await self.session.execute(statement.order_by(TerminologyCacheEntry.source_text))).scalars()
        return [
            CachedMapping(
                source_text=row.source_text,
                language=row.language,
                entity_type=row.entity_type,
                ontology_id=row.ontology_id,
                canonical_label=row.canonical_label,
                mapping_method=row.mapping_method,
                mapping_status=row.mapping_status,
                unmapped_reason=row.unmapped_reason,
                ontology_version=row.ontology_version,
            )
            for row in rows
        ]


__all__ = ["CachedMapping", "TerminologyCacheRepository"]
