"""Block-anchor persistence: store transactions and Phase 2 best-effort wiring."""

from __future__ import annotations

import pytest
from src.core.tools.parsing.contracts import DocumentMetadata, PageContent, ParseResult
from src.dao.postgresql.parsing.blocks import DocumentBlockRepository
from src.dao.postgresql.parsing.store import PostgresDocumentBlockStore
from src.pipeline.graph.phases.parsing import ParsingAdapter


def make_parse_result() -> ParseResult:
    return ParseResult(
        metadata=DocumentMetadata(total_pages=1, title="Caso"),
        pages=[PageContent(page_number=1, markdown="Relato de Caso\nPaciente de 48 anos.")],
        parser_used="mineru-remote",
        content_blocks=[
            {"type": "title", "page_idx": 0, "text": "Relato de Caso"},
            {"type": "text", "page_idx": 0, "text": "Paciente de 48 anos."},
        ],
    )


class _NoopSkill:
    async def parse_local_files_and_save(self, **_kwargs):  # pragma: no cover - unused
        raise AssertionError("parsing is not exercised here")


class _State:
    processing_run_id = "run-1"
    source_document_id = "doc-1"


@pytest.mark.asyncio
async def test_store_persists_blocks_in_its_own_transaction(db_engine_and_factory) -> None:
    session_factory = db_engine_and_factory
    store = PostgresDocumentBlockStore(session_factory, pipeline_version="1.0.0")

    count = await store.save_blocks(document_id="doc-1", result=make_parse_result())
    again = await store.save_blocks(document_id="doc-1", result=make_parse_result())

    assert count == again == 2
    async with session_factory() as session:
        rows = await DocumentBlockRepository(session).get_blocks("doc-1")
    assert [row.block_type for row in rows] == ["title", "text"]
    assert all(row.pipeline_version == "1.0.0" for row in rows)
    assert rows[0].section_heading == "Relato de Caso"


@pytest.mark.asyncio
async def test_phase_two_survives_a_failing_block_store() -> None:
    class _BrokenStore:
        async def save_blocks(self, *, document_id: str, result: ParseResult) -> int:
            raise RuntimeError("database unavailable")

    adapter = ParsingAdapter(_NoopSkill(), block_store=_BrokenStore())

    await adapter._persist_blocks(_State(), make_parse_result())  # must not raise


@pytest.mark.asyncio
async def test_phase_two_without_a_store_does_nothing() -> None:
    adapter = ParsingAdapter(_NoopSkill())

    await adapter._persist_blocks(_State(), make_parse_result())
