"""Tests for the incremental variant index read model."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from src.core.tools.review.contracts import EvidenceSearchResponse, EvidenceSearchResult
from src.dao.postgresql.review.variant_index_repo import (
    VariantIndexRepository,
    _merge_contributions,
)


class _FakeSearchService:
    """Return evidence rows for one source document on demand."""

    def __init__(self, items_by_document: dict[str, list[EvidenceSearchResult]]):
        self._items = items_by_document

    async def search_evidence(self, *, source_document_id=None, page=1, page_size=1, owner_user_id=None):
        del page, page_size, owner_user_id
        items = self._items.get(str(source_document_id), [])
        return EvidenceSearchResponse(items=items, total=len(items))


def _item(doc_id: UUID, *, field_count: int, confidence: float, status: str, variant: str = "c.92C>A"):
    return EvidenceSearchResult(
        group_id=f"gene=[GLA]|variant=[{variant}]",
        source_document_id=doc_id,
        gene="GLA",
        variant=variant,
        disease="Fabry disease",
        classification="Pathogenic",
        field_count=field_count,
        avg_confidence=confidence,
        review_status=status,
        canonical_evidence_id=uuid4(),
        created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        source_language="zh",
    )


@pytest.mark.asyncio
async def test_refresh_document_merges_and_removes_source_contributions(db_session) -> None:
    owner_id = uuid4()
    doc_a, doc_b = uuid4(), uuid4()
    search = _FakeSearchService({
        str(doc_a): [_item(doc_a, field_count=2, confidence=0.8, status="provisional")],
        str(doc_b): [_item(doc_b, field_count=3, confidence=0.6, status="approved")],
    })
    repo = VariantIndexRepository(db_session, search)

    await repo.refresh_document(doc_a, owner_user_id=owner_id)
    entry = (await repo.load_entries(owner_id))[0]
    assert entry.literature_count == 1
    assert entry.field_count == 2
    assert entry.source_document_ids == [str(doc_a)]
    assert entry.review_status == "provisional"

    await repo.refresh_document(doc_b, owner_user_id=owner_id)
    entry = (await repo.load_entries(owner_id))[0]
    assert entry.literature_count == 2
    assert entry.field_count == 5
    assert entry.avg_confidence == pytest.approx((0.8 * 2 + 0.6 * 3) / 5)
    assert entry.source_document_ids == sorted([str(doc_a), str(doc_b)])
    assert entry.review_status == "approved"

    search._items[str(doc_a)] = []
    await repo.refresh_document(doc_a, owner_user_id=owner_id)
    entry = (await repo.load_entries(owner_id))[0]
    assert entry.literature_count == 1
    assert entry.source_document_ids == [str(doc_b)]

    search._items[str(doc_b)] = []
    await repo.refresh_document(doc_b, owner_user_id=owner_id)
    assert await repo.load_entries(owner_id) == []


def test_merge_contributions_sums_progress_and_deduplicates_pairs() -> None:
    doc_a = str(uuid4())
    doc_b = str(uuid4())
    contributions = [
        {
            "gene": "GLA",
            "variant": "c.92C>A",
            "disease": "Fabry disease",
            "classification": "Pathogenic",
            "evidence_group_count": 1,
            "field_count": 2,
            "avg_confidence": 0.8,
            "category_distribution": {"A": 1, "B": 1},
            "review_status": "approved",
            "review_progress": {
                "total": 2, "reviewed": 2, "approved": 2, "corrected": 0,
                "rejected": 0, "provisional": 0, "reviewedPercent": 1.0,
            },
            "created_at": "2026-12-01T00:00:00",
            "group_ids": ["g1"],
            "source_document_ids": [doc_a],
            "source_languages": ["zh"],
            "group_document_pairs": [{"groupId": "g1", "sourceDocumentId": doc_a}],
            "representative": {"group_id": "g1"},
        },
        {
            "gene": "GLA",
            "variant": "c.92C>A",
            "disease": "Fabry disease",
            "classification": "Pathogenic",
            "evidence_group_count": 1,
            "field_count": 1,
            "avg_confidence": 0.5,
            "category_distribution": {"A": 1},
            "review_status": "rejected",
            "review_progress": {
                "total": 1, "reviewed": 1, "approved": 0, "corrected": 0,
                "rejected": 1, "provisional": 0, "reviewedPercent": 1.0,
            },
            "created_at": "2026-12-02T00:00:00",
            "group_ids": ["g2"],
            "source_document_ids": [doc_b],
            "source_languages": ["en"],
            "group_document_pairs": [{"groupId": "g2", "sourceDocumentId": doc_b}],
            "representative": {"group_id": "g2"},
        },
    ]

    entry = _merge_contributions("GLA:c.92C>A:Fabry disease", contributions)

    assert entry.field_count == 3
    assert entry.evidence_group_count == 2
    assert entry.literature_count == 2
    assert entry.avg_confidence == pytest.approx((0.8 * 2 + 0.5) / 3)
    assert entry.review_status == "rejected"
    assert entry.review_progress["total"] == 3
    assert entry.review_progress["reviewed"] == 3
    assert entry.category_distribution == {"A": 2, "B": 1}
    assert entry.source_languages == ["en", "zh"]
    assert [pair["groupId"] for pair in entry.group_document_pairs] == ["g1", "g2"]
    assert entry.representative["group_id"] == "g2"
