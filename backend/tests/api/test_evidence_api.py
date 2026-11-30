"""Tests for evidence API routes."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_patch_evidence_returns_updated_card(async_client: AsyncClient):
    """PATCH /api/v1/evidence/{id} applies patch and returns result."""
    from src.core.tools.review.contracts import ReviewStatus
    from src.dao.postgresql.review.feedback_store import PatchResult

    evidence_id = uuid4()
    mock_result = PatchResult(
        canonical_evidence_id=evidence_id,
        old_status=ReviewStatus.PROVISIONAL,
        new_status=ReviewStatus.CORRECTED,
        deltas=1,
        field_deltas=[],
    )

    # Patch in the route module where get_review_factory is bound
    with patch("src.api.wiring.PostgresFeedbackStore") as mock_store_cls:
        mock_service = MagicMock()
        mock_service.patch_evidence = AsyncMock(return_value=mock_result)
        mock_store_cls.return_value = mock_service

        response = await async_client.patch(
            f"/api/v1/evidence/{evidence_id}",
            json={"fields": {"gene": "BRCA1"}, "change_reason": "test"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["canonical_evidence_id"] == str(evidence_id)
        assert data["new_status"] == "corrected"


@pytest.mark.asyncio
async def test_patch_evidence_404_for_unknown(async_client: AsyncClient):
    """PATCH /api/v1/evidence/{id} returns 404 for unknown evidence."""
    from src.utils.exceptions import RecordNotFoundError

    with patch("src.api.wiring.PostgresFeedbackStore") as mock_store_cls:
        mock_service = MagicMock()
        mock_service.patch_evidence = AsyncMock(side_effect=RecordNotFoundError("missing"))
        mock_store_cls.return_value = mock_service

        response = await async_client.patch(
            f"/api/v1/evidence/{uuid4()}",
            json={"fields": {"gene": "BRCA1"}},
        )
        assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_evidence_group_detail(async_client: AsyncClient):
    """GET /api/v1/evidence/groups/{group_id} returns grouped evidence detail."""
    from src.core.tools.review.contracts import (
        EvidenceFieldDistribution,
        EvidenceGroupDetailResponse,
    )

    source_document_id = uuid4()
    group_id = "gene=['BRCA1']|variant=['c.68_69delAG']"
    mock_response = EvidenceGroupDetailResponse(
        group_id=group_id,
        source_document_id=source_document_id,
        title="BRCA1 clinical evidence paper",
        gene="BRCA1",
        variant="c.68_69delAG",
        disease="Hereditary breast and ovarian cancer",
        classification="Pathogenic",
        item_count=0,
        avg_confidence=None,
        distribution=EvidenceFieldDistribution(),
        items=[],
        traces=[],
    )

    with patch("src.api.wiring.PostgresEvidenceStore") as mock_store_cls:
        mock_store = MagicMock()
        mock_store.group_detail = AsyncMock(return_value=mock_response)
        mock_store_cls.return_value = mock_store

        response = await async_client.get("/api/v1/evidence/groups/detail", params={"group_id": group_id})

    assert response.status_code == 200
    data = response.json()
    assert data["group_id"] == group_id
    assert data["title"] == "BRCA1 clinical evidence paper"
    assert data["gene"] == "BRCA1"


@pytest.mark.asyncio
async def test_get_evidence_group_detail_returns_404(async_client: AsyncClient):
    """GET /api/v1/evidence/groups/{group_id} returns 404 when group is missing."""
    from src.utils.exceptions import RecordNotFoundError

    with patch("src.api.wiring.PostgresEvidenceStore") as mock_store_cls:
        mock_store = MagicMock()
        mock_store.group_detail = AsyncMock(side_effect=RecordNotFoundError("missing"))
        mock_store_cls.return_value = mock_store

        response = await async_client.get("/api/v1/evidence/groups/detail", params={"group_id": "missing-group"})

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_bulk_review_updates_all_ids_and_reports_missing(async_client: AsyncClient):
    """POST /evidence/bulk-review patches ids in one store call."""
    from src.ports.review import BulkPatchResult

    good_a, good_b, missing = uuid4(), uuid4(), uuid4()

    with patch("src.api.wiring.PostgresFeedbackStore") as mock_store_cls:
        mock_service = MagicMock()
        mock_service.patch_evidence_bulk = AsyncMock(
            return_value=BulkPatchResult(updated=2, failed=[missing]),
        )
        mock_store_cls.return_value = mock_service

        response = await async_client.post(
            "/api/v1/evidence/bulk-review",
            json={
                "canonical_evidence_ids": [str(good_a), str(missing), str(good_b)],
                "new_status": "approved",
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert data["updated"] == 2
    assert data["failed"] == [str(missing)]
    kwargs = mock_service.patch_evidence_bulk.await_args.kwargs
    assert kwargs["canonical_evidence_ids"] == [good_a, missing, good_b]
    assert kwargs["patch"].new_status.value == "approved"


@pytest.mark.asyncio
async def test_variant_index_forwards_unmapped_filter(async_client: AsyncClient):
    """GET /evidence/variants forwards the unmapped-only view to the store."""
    from src.core.tools.review.contracts import (
        VariantSearchCandidatesResponse,
        VariantSearchResponse,
        VariantSearchStatsResponse,
    )

    with patch("src.api.wiring.PostgresEvidenceStore") as mock_store_cls:
        mock_store = MagicMock()
        mock_store.search_variants = AsyncMock(
            return_value=VariantSearchResponse(
                items=[],
                total=0,
                page=1,
                page_size=24,
                stats=VariantSearchStatsResponse(
                    total_variants=0,
                    total_evidence_groups=0,
                    total_literature=0,
                    avg_confidence=0.0,
                    unmapped_variants=0,
                    classification_distribution={},
                ),
                candidates=VariantSearchCandidatesResponse(),
            )
        )
        mock_store_cls.return_value = mock_store

        response = await async_client.get(
            "/api/v1/evidence/variants",
            params={"unmapped_only": "true", "page": 1, "page_size": 24},
        )

    assert response.status_code == 200
    kwargs = mock_store.search_variants.await_args.kwargs
    assert kwargs["unmapped_only"] is True
