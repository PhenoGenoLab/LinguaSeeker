"""Construct Phase 5 persistence stores from one session factory."""

from __future__ import annotations

from typing import Any

from src.dao.postgresql.review.chat_store import PostgresChatStore
from src.dao.postgresql.review.feedback_store import PostgresFeedbackStore
from src.dao.postgresql.review.source_link_store import PostgresSourceLinkStore
from src.dao.redis.variant_search_cache import VariantSearchCache


class PostgresReviewStoreFactory:
    """Create review stores that share a session factory."""

    def __init__(self, session_factory: Any, *, variant_cache: VariantSearchCache | None = None) -> None:
        self._session_factory = session_factory
        self._variant_cache = variant_cache

    def chat_store(self) -> PostgresChatStore:
        return PostgresChatStore(self._session_factory)

    def feedback_store(self) -> PostgresFeedbackStore:
        return PostgresFeedbackStore(self._session_factory, variant_cache=self._variant_cache)

    def source_link_store(self) -> PostgresSourceLinkStore:
        return PostgresSourceLinkStore(self._session_factory)
