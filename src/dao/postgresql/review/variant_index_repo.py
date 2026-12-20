"""Materialized variant index maintained per source document.

The evidence database reads variant-centric rows. Rebuilding that aggregation
from canonical evidence on every request scans the whole corpus, so this
repository stores one row per variant slug plus a ``sources`` map holding each
document's partial aggregation. A run or review recomputes only the affected
document and merges the result into the affected rows.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.review.variant_aggregation import (
    VariantIndexEntry,
    aggregate_variants,
    classify_level,
    compute_review_status,
)
from src.dao.postgresql.models import CanonicalEvidenceItem
from src.dao.postgresql.models import VariantIndexEntry as VariantIndexRow

if TYPE_CHECKING:
    from src.dao.postgresql.review.search_service import SearchService

VARIANT_AGGREGATE_MAX_ROWS = 50_000


def _owner_filter(owner_id: UUID | None):
    return (
        VariantIndexRow.owner_user_id.is_(None)
        if owner_id is None
        else VariantIndexRow.owner_user_id == owner_id
    )


def _canonical_owner_filter(owner_id: UUID | None):
    return (
        CanonicalEvidenceItem.owner_user_id.is_(None)
        if owner_id is None
        else CanonicalEvidenceItem.owner_user_id == owner_id
    )


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _entry_to_contribution(entry: VariantIndexEntry) -> dict[str, Any]:
    """Serialize one document's aggregation for the ``sources`` map."""
    return {
        "variant_slug": entry.variant_slug,
        "gene": entry.gene,
        "variant": entry.variant,
        "disease": entry.disease,
        "classification": entry.classification,
        "classification_level": entry.classification_level,
        "evidence_group_count": entry.evidence_group_count,
        "literature_count": entry.literature_count,
        "avg_confidence": entry.avg_confidence,
        "field_count": entry.field_count,
        "category_distribution": entry.category_distribution,
        "review_status": entry.review_status,
        "review_progress": entry.review_progress,
        "created_at": entry.created_at,
        "group_ids": entry.group_ids,
        "source_document_ids": entry.source_document_ids,
        "source_languages": entry.source_languages,
        "group_document_pairs": entry.group_document_pairs,
        "representative": entry.representative,
    }


def _merge_contributions(slug: str, contributions: list[dict[str, Any]]) -> VariantIndexEntry:
    """Merge per-document contributions into one variant row."""
    if not contributions:
        raise ValueError("variant index merge requires at least one contribution")

    latest = max(contributions, key=lambda item: item.get("created_at") or "")
    first = contributions[0]
    gene = latest.get("gene") or first.get("gene") or ""
    variant = latest.get("variant") or first.get("variant") or ""
    disease = latest.get("disease") or first.get("disease") or ""
    classification = latest.get("classification") or first.get("classification") or ""

    field_count = sum(int(item.get("field_count") or 0) for item in contributions)
    weighted = sum(
        float(item.get("avg_confidence") or 0) * int(item.get("field_count") or 0)
        for item in contributions
    )
    avg_confidence = weighted / field_count if field_count > 0 else 0.0

    progress = {
        "total": 0,
        "reviewed": 0,
        "approved": 0,
        "corrected": 0,
        "rejected": 0,
        "provisional": 0,
    }
    for item in contributions:
        item_progress = item.get("review_progress") or {}
        for key in progress:
            progress[key] += int(item_progress.get(key, 0))
    progress["reviewedPercent"] = progress["reviewed"] / progress["total"] if progress["total"] else 0.0

    category_keys = sorted(
        {
            key
            for item in contributions
            for key in (item.get("category_distribution") or {})
        }
    )
    category_distribution = {
        key: sum(int((item.get("category_distribution") or {}).get(key, 0)) for item in contributions)
        for key in category_keys
    }

    group_ids = sorted(
        {
            group_id
            for item in contributions
            for group_id in (item.get("group_ids") or [])
            if group_id
        }
    )
    source_document_ids = sorted(
        {
            doc_id
            for item in contributions
            for doc_id in (item.get("source_document_ids") or [])
            if doc_id
        }
    )
    source_languages = sorted(
        {
            language
            for item in contributions
            for language in (item.get("source_languages") or [])
            if language
        }
    )
    pair_index: dict[tuple[str, str], dict[str, str]] = {}
    for item in contributions:
        for pair in item.get("group_document_pairs") or []:
            group_id = str(pair.get("groupId") or pair.get("group_id") or "")
            source_document_id = str(pair.get("sourceDocumentId") or pair.get("source_document_id") or "")
            if group_id and source_document_id:
                pair_index[(group_id, source_document_id)] = {
                    "groupId": group_id,
                    "sourceDocumentId": source_document_id,
                }
    group_document_pairs = [pair_index[key] for key in sorted(pair_index)]

    return VariantIndexEntry(
        variant_slug=slug,
        gene=gene,
        variant=variant,
        disease=disease,
        classification=classification,
        classification_level=classify_level(classification),
        evidence_group_count=sum(int(item.get("evidence_group_count") or 0) for item in contributions),
        literature_count=len(source_document_ids),
        avg_confidence=avg_confidence,
        field_count=field_count,
        category_distribution=category_distribution,
        review_status=compute_review_status(
            str(item.get("review_status") or "provisional") for item in contributions
        ),
        review_progress=progress,
        created_at=max(
            (str(item.get("created_at")) for item in contributions if item.get("created_at")),
            default=None,
        ),
        group_ids=group_ids,
        source_document_ids=source_document_ids,
        source_languages=source_languages,
        group_document_pairs=group_document_pairs,
        representative=dict(latest.get("representative") or first.get("representative") or {}),
    )


def _apply_entry(row: VariantIndexRow, entry: VariantIndexEntry, sources: dict[str, Any]) -> None:
    row.variant_slug = entry.variant_slug
    row.gene = entry.gene
    row.variant = entry.variant
    row.disease = entry.disease
    row.classification = entry.classification
    row.classification_level = entry.classification_level
    row.evidence_group_count = entry.evidence_group_count
    row.literature_count = entry.literature_count
    row.avg_confidence = entry.avg_confidence
    row.field_count = entry.field_count
    row.category_distribution = entry.category_distribution
    row.review_status = entry.review_status
    row.review_progress = entry.review_progress
    row.evidence_created_at = _parse_datetime(entry.created_at)
    row.group_ids = entry.group_ids
    row.source_document_ids = entry.source_document_ids
    row.source_languages = entry.source_languages
    row.group_document_pairs = entry.group_document_pairs
    row.representative = entry.representative
    row.sources = sources


def _row_to_entry(row: VariantIndexRow) -> VariantIndexEntry:
    created_at = row.evidence_created_at.isoformat() if row.evidence_created_at else None
    return VariantIndexEntry(
        variant_slug=row.variant_slug,
        gene=row.gene or "",
        variant=row.variant or "",
        disease=row.disease or "",
        classification=row.classification or "",
        classification_level=row.classification_level or "uncertain",
        evidence_group_count=row.evidence_group_count or 0,
        literature_count=row.literature_count or 0,
        avg_confidence=float(row.avg_confidence or 0),
        field_count=row.field_count or 0,
        category_distribution=dict(row.category_distribution or {}),
        review_status=row.review_status or "provisional",
        review_progress=dict(row.review_progress or {}),
        created_at=created_at,
        group_ids=list(row.group_ids or []),
        source_document_ids=list(row.source_document_ids or []),
        source_languages=list(row.source_languages or []),
        group_document_pairs=list(row.group_document_pairs or []),
        representative=dict(row.representative or {}),
    )


class VariantIndexRepository:
    """Read and incrementally maintain ``variant_index_entries``."""

    def __init__(self, session: AsyncSession, search_service: SearchService):
        self._session = session
        self._search = search_service

    async def has_evidence(self, owner_user_id: UUID | None = None) -> bool:
        stmt = (
            select(CanonicalEvidenceItem.canonical_evidence_id)
            .where(_canonical_owner_filter(owner_user_id))
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def load_entries(self, owner_user_id: UUID | None = None) -> list[VariantIndexEntry]:
        stmt = (
            select(VariantIndexRow)
            .where(_owner_filter(owner_user_id))
            .order_by(
                VariantIndexRow.literature_count.desc(),
                VariantIndexRow.evidence_created_at.desc().nullslast(),
            )
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_row_to_entry(row) for row in rows]

    async def refresh_document(
        self,
        source_document_id: UUID | str,
        owner_user_id: UUID | str | None = None,
    ) -> None:
        """Recompute one document's contributions and merge affected rows."""
        doc_id = UUID(str(source_document_id))
        owner_id = UUID(str(owner_user_id)) if owner_user_id else None
        await self._lock("variant_index_refresh")

        response = await self._search.search_evidence(
            source_document_id=doc_id,
            page=1,
            page_size=VARIANT_AGGREGATE_MAX_ROWS,
            owner_user_id=owner_id,
        )
        contributions = {
            entry.variant_slug: _entry_to_contribution(entry)
            for entry in aggregate_variants(response.items)
        }
        doc_key = str(doc_id)

        rows = (
            await self._session.execute(select(VariantIndexRow).where(_owner_filter(owner_id)))
        ).scalars().all()
        existing = {row.variant_slug: row for row in rows}
        affected = set(contributions)
        for row in rows:
            if doc_key in (row.sources or {}):
                affected.add(row.variant_slug)

        for slug in sorted(affected):
            row = existing.get(slug)
            if row is None:
                if slug not in contributions:
                    continue
                row = VariantIndexRow(
                    owner_user_id=owner_id,
                    variant_slug=slug,
                    sources={},
                )
                self._session.add(row)
            sources = dict(row.sources or {})
            if slug in contributions:
                sources[doc_key] = contributions[slug]
            else:
                sources.pop(doc_key, None)
            if not sources:
                await self._session.delete(row)
                continue
            _apply_entry(row, _merge_contributions(slug, list(sources.values())), sources)

        await self._session.flush()

    async def refresh_all(self, owner_user_id: UUID | str | None = None) -> None:
        """Rebuild every row for one owner (bootstrap / admin repair)."""
        owner_id = UUID(str(owner_user_id)) if owner_user_id else None
        await self._lock("variant_index_refresh")
        response = await self._search.search_evidence(
            page=1,
            page_size=VARIANT_AGGREGATE_MAX_ROWS,
            owner_user_id=owner_id,
        )
        if response.total > VARIANT_AGGREGATE_MAX_ROWS:
            raise RuntimeError(
                f"Variant index rebuild exceeds {VARIANT_AGGREGATE_MAX_ROWS} evidence groups"
            )

        by_document: dict[str, list] = {}
        for item in response.items:
            by_document.setdefault(str(item.source_document_id), []).append(item)

        sources_by_slug: dict[str, dict[str, Any]] = {}
        for doc_key, items in by_document.items():
            for entry in aggregate_variants(items):
                sources_by_slug.setdefault(entry.variant_slug, {})[doc_key] = _entry_to_contribution(entry)

        await self._session.execute(delete(VariantIndexRow).where(_owner_filter(owner_id)))
        for slug, sources in sources_by_slug.items():
            row = VariantIndexRow(owner_user_id=owner_id, variant_slug=slug, sources={})
            _apply_entry(row, _merge_contributions(slug, list(sources.values())), sources)
            self._session.add(row)
        await self._session.flush()

    async def _lock(self, key: str) -> None:
        bind = self._session.get_bind()
        if bind.dialect.name == "postgresql":
            await self._session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                {"key": key},
            )
