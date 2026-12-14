"""Redis read-through cache for complete variant-index query responses."""

from __future__ import annotations

import json
from asyncio import timeout
from hashlib import sha256
from uuid import UUID, uuid4

from loguru import logger
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.core.tools.review.contracts import VariantSearchResponse

_CACHE_TIMEOUT = 0.1
_RESPONSE_TTL = 60
_GENERATION_TTL = 3600


class VariantSearchCache:
    """Use per-owner generations so in-flight reads cannot refill invalidated keys."""

    def __init__(self, client: Redis, environment: str) -> None:
        self._client = client
        self._prefix = f"lingseeker:{environment}:variant-search:v1"

    def _scope(self, owner_user_id: UUID | str | None) -> str:
        return f"{self._prefix}:{UUID(str(owner_user_id)) if owner_user_id else 'public'}"

    async def read(
        self,
        owner_user_id: UUID | None,
        params: tuple[str | int | bool | None, ...],
    ) -> tuple[str | None, VariantSearchResponse | None]:
        scope = self._scope(owner_user_id)
        key = None
        try:
            async with timeout(_CACHE_TIMEOUT):
                candidate = uuid4().hex
                # SET NX GET atomically returns the current generation, or stores candidate.
                generation = await self._client.set(
                    f"{scope}:generation", candidate, nx=True, get=True, ex=_GENERATION_TTL
                )
                if isinstance(generation, bytes):
                    generation = generation.decode("ascii")
                digest = sha256(json.dumps(params, separators=(",", ":")).encode()).hexdigest()
                key = f"{scope}:{generation or candidate}:{digest}"
                raw = await self._client.get(key)
            return key, VariantSearchResponse.model_validate_json(raw) if raw is not None else None
        except ValidationError:
            return key, None
        except (RedisError, TimeoutError) as exc:
            logger.debug("Variant search cache read skipped: {}", type(exc).__name__)
            return None, None

    async def write(self, key: str, response: VariantSearchResponse) -> None:
        try:
            async with timeout(_CACHE_TIMEOUT):
                await self._client.set(key, response.model_dump_json(), ex=_RESPONSE_TTL)
        except (RedisError, TimeoutError) as exc:
            logger.debug("Variant search cache fill skipped: {}", type(exc).__name__)

    async def invalidate(self, owner_user_id: UUID | str | None) -> None:
        try:
            async with timeout(_CACHE_TIMEOUT):
                await self._client.set(f"{self._scope(owner_user_id)}:generation", uuid4().hex, ex=_GENERATION_TTL)
        except (RedisError, TimeoutError) as exc:
            logger.warning("Variant search cache invalidation skipped: {}", type(exc).__name__)
