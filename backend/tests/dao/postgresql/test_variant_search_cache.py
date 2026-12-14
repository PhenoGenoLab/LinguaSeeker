"""Variant search cache and the PostgreSQL fallback boundaries."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError
from sqlalchemy.exc import ProgrammingError

from src.core.tools.review.contracts import EvidencePatchRequest, EvidenceSearchResponse, ReviewStatus
from src.dao.postgresql.review.evidence_store import PostgresEvidenceStore
from src.dao.postgresql.review.feedback_store import PostgresFeedbackStore
from src.dao.postgresql.review.search_service import SearchService
from src.dao.postgresql.review.variant_index_repo import VariantIndexRepository
from src.dao.redis.variant_search_cache import VariantSearchCache
from src.ports.review import PatchResult


class RedisBoundary:
    def __init__(self):
        self.values = {}
        self.unavailable = False

    async def set(self, key, value, *, nx=False, get=False, ex):
        if self.unavailable:
            raise ConnectionError("test connection lost")
        old = self.values.get(key)
        if not nx or old is None:
            self.values[key] = value
        return old if get else True

    async def get(self, key):
        return self.values.get(key)


@pytest.fixture
def cache():
    return VariantSearchCache(RedisBoundary(), "test")


@pytest.mark.asyncio
async def test_cache_miss_uses_warm_index_even_for_zero_matches_then_skips_database(cache):
    sessions = MagicMock()
    store = PostgresEvidenceStore(sessions, variant_cache=cache)
    index = AsyncMock(
        return_value=[
            SimpleNamespace(
                variant_slug="BRCA1:c.1A>G",
                gene="BRCA1",
                variant="c.1A>G",
                disease="",
                group_ids=[],
                source_document_ids=[],
                classification_level="uncertain",
            )
        ]
    )
    with (
        patch.object(VariantIndexRepository, "load_entries", index),
        patch.object(SearchService, "search_evidence", new_callable=AsyncMock) as raw,
    ):
        response = await store.search_variants(gene="CFTR")
        assert response.total == 0
        assert response.candidates.genes == ["BRCA1"]
        assert await store.search_variants(gene="CFTR") == response
        index.assert_awaited_once_with(None)
        raw.assert_not_awaited()
        sessions.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("missing_table", [False, True])
async def test_missing_index_falls_back_without_rebuilding(cache, missing_table):
    session = AsyncMock()
    sessions = MagicMock()
    sessions.return_value.__aenter__.return_value = session
    missing = ProgrammingError("SELECT ... FROM variant_index_entries", None, Exception("undefined table"))
    missing.orig.sqlstate = "42P01"
    lookup = AsyncMock(side_effect=missing if missing_table else None, return_value=[])

    async def raw_search(**kwargs):
        if missing_table:
            session.rollback.assert_awaited_once()
        return EvidenceSearchResponse(items=[], total=0, page=1, page_size=50_000)

    with (
        patch.object(VariantIndexRepository, "load_entries", lookup),
        patch.object(VariantIndexRepository, "refresh_all", new_callable=AsyncMock) as rebuild,
        patch.object(SearchService, "search_evidence", new=AsyncMock(side_effect=raw_search)) as raw,
    ):
        store = PostgresEvidenceStore(sessions, variant_cache=cache)
        assert (await store.search_variants()).total == 0
        assert (await store.search_variants()).total == 0
        raw.assert_awaited_once()
        rebuild.assert_not_awaited()
        session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_redis_failure_does_not_block_postgresql():
    redis = RedisBoundary()
    redis.unavailable = True
    store = PostgresEvidenceStore(MagicMock(), variant_cache=VariantSearchCache(redis, "test"))
    with (
        patch.object(VariantIndexRepository, "load_entries", new=AsyncMock(return_value=[])),
        patch.object(SearchService, "search_evidence", new_callable=AsyncMock) as raw,
    ):
        raw.return_value = EvidenceSearchResponse(items=[], total=0, page=1, page_size=50_000)
        assert (await store.search_variants()).total == 0
        raw.assert_awaited_once()


@pytest.mark.asyncio
async def test_committed_review_invalidates_only_its_owner_and_disarms_old_fill(cache):
    owner, other, evidence_id = uuid4(), uuid4(), uuid4()
    params = ("BRCA1", 1, 24)
    stale_key, _ = await cache.read(owner, params)
    other_key, _ = await cache.read(other, params)
    public_key, _ = await cache.read(None, params)
    second_page, _ = await cache.read(owner, ("BRCA1", 2, 24))
    assert len({stale_key, other_key, public_key, second_page}) == 4
    assert stale_key is not None and other_key is not None
    with (
        patch.object(VariantIndexRepository, "load_entries", new=AsyncMock(return_value=[])),
        patch.object(SearchService, "search_evidence", new_callable=AsyncMock) as raw,
    ):
        raw.return_value = EvidenceSearchResponse(items=[], total=0, page=1, page_size=50_000)
        empty = await SearchService(AsyncMock()).search_variants()
    await cache.write(stale_key, empty)
    await cache.write(other_key, empty)
    session = AsyncMock()
    sessions = MagicMock()
    sessions.return_value.__aenter__.return_value = session

    async def commit():
        assert (await cache.read(owner, params))[1] == empty

    session.commit.side_effect = commit
    result = PatchResult(evidence_id, ReviewStatus.PROVISIONAL, ReviewStatus.APPROVED, 0, [])
    with patch(
        "src.dao.postgresql.review.feedback_store.FeedbackService.patch_evidence", new=AsyncMock(return_value=result)
    ):
        store = PostgresFeedbackStore(sessions, variant_cache=cache)
        await store.patch_evidence(
            canonical_evidence_id=evidence_id,
            patch=EvidencePatchRequest(fields={}, new_status=ReviewStatus.APPROVED),
            owner_user_id=owner,
        )
    await cache.write(stale_key, empty)
    assert (await cache.read(owner, params))[1] is None
    assert (await cache.read(other, params))[1] == empty
