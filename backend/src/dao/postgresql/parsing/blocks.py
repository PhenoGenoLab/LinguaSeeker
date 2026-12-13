"""Persistence for parsed document blocks (deterministic fact anchors)."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.tools.parsing.blocks import ParsedBlock
from src.dao.postgresql.models import DocumentBlock


class DocumentBlockRepository:
    """Upsert and read document blocks by position or id.

    The upsert is a read-modify-write over the document's existing rows rather
    than ``ON CONFLICT``: the same code path then behaves identically on
    PostgreSQL and on the SQLite unit-test database, and re-parsing a document
    is idempotent on the ``(document_id, page_number, block_index)`` key.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_blocks(self, document_id: str, blocks: Sequence[ParsedBlock]) -> None:
        """Insert new blocks and update existing positions in one transaction."""
        if not blocks:
            return
        existing = {(block.page_number, block.block_index): block for block in await self.get_blocks(document_id)}
        for parsed in blocks:
            row = existing.get((parsed.page_number, parsed.block_index))
            if row is None:
                self.session.add(
                    DocumentBlock(
                        block_id=parsed.block_id,
                        document_id=parsed.document_id,
                        page_number=parsed.page_number,
                        block_index=parsed.block_index,
                        block_type=parsed.block_type,
                        text=parsed.text,
                        bbox=parsed.bbox,
                        section_heading=parsed.section_heading,
                        source_hash=parsed.source_hash,
                        pipeline_version=parsed.pipeline_version,
                    )
                )
                continue
            row.block_type = parsed.block_type
            row.text = parsed.text
            row.bbox = parsed.bbox
            row.section_heading = parsed.section_heading
            row.source_hash = parsed.source_hash
            row.pipeline_version = parsed.pipeline_version
        await self.session.flush()

    async def get_blocks(self, document_id: str) -> list[DocumentBlock]:
        """Return every block of one document in reading order."""
        statement = (
            select(DocumentBlock)
            .where(DocumentBlock.document_id == document_id)
            .order_by(DocumentBlock.page_number, DocumentBlock.block_index)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def get_block(self, block_id: str) -> DocumentBlock | None:
        """Return one block by id, or ``None`` when it does not exist."""
        statement = select(DocumentBlock).where(DocumentBlock.block_id == block_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()


__all__ = ["DocumentBlockRepository"]
