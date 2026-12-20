"""Transaction-owning block persistence for the parsing phase."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.parsing.blocks import blocks_from_parse_result
from src.core.tools.parsing.contracts import ParseResult
from src.dao.postgresql.parsing.blocks import DocumentBlockRepository


class PostgresDocumentBlockStore:
    """Persist parsed blocks in their own transaction.

    Phase 2 writes files and then blocks. Giving the block write its own session
    keeps that phase free of transaction plumbing, and a persistence failure can
    be logged without discarding an otherwise successful parse.
    """

    def __init__(
        self,
        session_factory: Callable[[], AbstractAsyncContextManager[AsyncSession]],
        *,
        pipeline_version: str,
    ) -> None:
        self._session_factory = session_factory
        self._pipeline_version = pipeline_version

    async def save_blocks(self, *, document_id: str, result: ParseResult) -> int:
        """Write every block of ``result`` for ``document_id``; return the count."""
        blocks = blocks_from_parse_result(
            result,
            document_id=document_id,
            pipeline_version=self._pipeline_version,
        )
        async with self._session_factory() as session:
            await DocumentBlockRepository(session).upsert_blocks(document_id, blocks)
            await session.commit()
        return len(blocks)


__all__ = ["PostgresDocumentBlockStore"]
