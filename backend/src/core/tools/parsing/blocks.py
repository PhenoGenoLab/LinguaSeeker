"""Deterministic conversion of a parse result into persistent document blocks.

A block is the finest evidence anchor the fact chain has: every fact quote is
contained in one block, so a fact can be re-read from PostgreSQL without
keeping the whole parsed document. Conversion is pure: no I/O, no DB, no parser
call. Block ids are derived from ``(document_id, page_number, block_index)`` so
re-parsing the same document keeps referencing the same anchors.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import uuid
from typing import Any, Protocol

from .contracts import ParseResult

# Fixed namespace so block ids are reproducible across processes and hosts.
BLOCK_ID_NAMESPACE = uuid.UUID("2f8d3f6a-5f2c-4c1b-9a10-b4a0f0d9c7e1")

HEADING_BLOCK_TYPES: frozenset[str] = frozenset({"title"})
_SKIPPED_BLOCK_TYPES: frozenset[str] = frozenset({"header", "footer", "page_number", "page_footnote"})


@dataclass(frozen=True)
class ParsedBlock:
    """One parsed layout block ready for persistence."""

    block_id: str
    document_id: str
    page_number: int
    block_index: int
    block_type: str
    text: str | None
    bbox: dict[str, float] | None
    section_heading: str | None
    source_hash: str
    pipeline_version: str


class DocumentBlockSink(Protocol):
    """Persistence boundary for parsed blocks (implemented by the DAO layer)."""

    async def upsert_blocks(self, document_id: str, blocks: list[ParsedBlock]) -> None: ...


class ParsedBlockStore(Protocol):
    """Phase-2 boundary: persist a whole parse result as block anchors.

    Implementations own the transaction so the parsing phase never sees a
    database session.
    """

    async def save_blocks(self, *, document_id: str, result: ParseResult) -> int: ...


def block_id_for(document_id: str, page_number: int, block_index: int) -> str:
    """Stable uuid for one document position."""
    name = f"{document_id}:{page_number}:{block_index}"
    return str(uuid.uuid5(BLOCK_ID_NAMESPACE, name))


def source_hash_of(result: ParseResult) -> str:
    """SHA-256 of the parsed document text that the blocks belong to."""
    return sha256(result.full_markdown.encode("utf-8")).hexdigest()


def _block_text(block: dict[str, Any]) -> str | None:
    """Readable text of a MinerU block, or ``None`` for non-textual blocks."""
    for key in ("text", "table_body", "content", "code_body"):
        value = block.get(key)
        if isinstance(value, str) and value.strip():
            return value
    items = block.get("list_items")
    if isinstance(items, list):
        joined = "\n".join(str(item) for item in items if str(item).strip())
        if joined:
            return joined
    return None


def _block_bbox(block: dict[str, Any]) -> dict[str, float] | None:
    """Normalise MinerU's ``[x0, y0, x1, y1]`` box into a named mapping."""
    raw = block.get("bbox")
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(value) for value in raw)
    except (TypeError, ValueError):
        return None
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1}


def blocks_from_parse_result(
    result: ParseResult,
    *,
    document_id: str,
    pipeline_version: str,
) -> list[ParsedBlock]:
    """Convert ``content_blocks`` into positioned rows with section headings.

    Falls back to one block per page when the parser produced no content blocks,
    so every document still has at least a page-level anchor.
    """
    raw_blocks: list[dict[str, Any]] = [block for block in result.content_blocks if isinstance(block, dict)]
    if not raw_blocks:
        return _page_level_blocks(result, document_id=document_id, pipeline_version=pipeline_version)

    blocks: list[ParsedBlock] = []
    page_counters: dict[int, int] = {}
    heading: str | None = None
    for raw in raw_blocks:
        block_type = str(raw.get("type") or "text")
        if block_type in _SKIPPED_BLOCK_TYPES:
            continue
        page_number = int(raw.get("page_idx", 0) or 0) + 1
        block_index = page_counters.get(page_number, 0)
        page_counters[page_number] = block_index + 1
        text = _block_text(raw)
        if block_type in HEADING_BLOCK_TYPES and text and text.strip():
            heading = text.strip()
        blocks.append(
            ParsedBlock(
                block_id=block_id_for(document_id, page_number, block_index),
                document_id=document_id,
                page_number=page_number,
                block_index=block_index,
                block_type=block_type,
                text=text,
                bbox=_block_bbox(raw),
                section_heading=heading,
                source_hash=source_hash_of(result),
                pipeline_version=pipeline_version,
            )
        )
    return blocks


def _page_level_blocks(result: ParseResult, *, document_id: str, pipeline_version: str) -> list[ParsedBlock]:
    blocks: list[ParsedBlock] = []
    digest = source_hash_of(result)
    for index, page in enumerate(result.pages):
        text = page.markdown or ""
        if not text.strip():
            continue
        blocks.append(
            ParsedBlock(
                block_id=block_id_for(document_id, page.page_number, 0),
                document_id=document_id,
                page_number=page.page_number,
                block_index=0,
                block_type="text",
                text=text,
                bbox=None,
                section_heading=None,
                source_hash=digest,
                pipeline_version=pipeline_version,
            )
        )
    return blocks


__all__ = [
    "BLOCK_ID_NAMESPACE",
    "DocumentBlockSink",
    "ParsedBlock",
    "ParsedBlockStore",
    "block_id_for",
    "blocks_from_parse_result",
    "source_hash_of",
]
