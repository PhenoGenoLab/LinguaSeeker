"""``DocumentBlockRepository`` upsert behaviour and block conversion."""

from __future__ import annotations

import pytest
import pytest_asyncio

from src.core.tools.parsing.blocks import block_id_for, blocks_from_parse_result
from src.core.tools.parsing.contracts import DocumentMetadata, PageContent, ParseResult
from src.dao.postgresql.parsing.blocks import DocumentBlockRepository

CONTENT_BLOCKS: list[dict] = [
    {"type": "title", "page_idx": 0, "text": "Relato de Caso", "bbox": [1.0, 2.0, 3.0, 4.0]},
    {"type": "text", "page_idx": 0, "text": "Paciente de 48 anos com diabetes neonatal."},
    {"type": "text", "page_idx": 0, "text": "Variante NM_000352.6:c.4306C>T no gene ABCC8."},
    {"type": "header", "page_idx": 0, "text": "Rodapé"},
    {"type": "title", "page_idx": 1, "text": "Discussão"},
    {"type": "table", "page_idx": 1, "table_body": "<table><tr><td>DLCO 53%</td></tr></table>"},
]


def make_parse_result(blocks: list[dict] | None = None) -> ParseResult:
    return ParseResult(
        metadata=DocumentMetadata(total_pages=2, title="Caso"),
        pages=[
            PageContent(page_number=1, markdown="Relato de Caso\nPaciente de 48 anos."),
            PageContent(page_number=2, markdown="Discussão"),
        ],
        parser_used="mineru-remote",
        content_blocks=blocks if blocks is not None else list(CONTENT_BLOCKS),
    )


@pytest_asyncio.fixture
async def repository(db_session):
    return DocumentBlockRepository(db_session)


@pytest.mark.asyncio
async def test_upsert_is_idempotent_on_position(repository, db_session) -> None:
    result = make_parse_result()
    await repository.upsert_blocks(
        "doc-1", blocks_from_parse_result(result, document_id="doc-1", pipeline_version="1.0.0")
    )
    await db_session.commit()

    first = await repository.get_blocks("doc-1")
    await repository.upsert_blocks(
        "doc-1", blocks_from_parse_result(result, document_id="doc-1", pipeline_version="1.0.0")
    )
    await db_session.commit()
    second = await repository.get_blocks("doc-1")

    assert [row.block_id for row in first] == [row.block_id for row in second]
    assert len(second) == len(first) == 5  # header blocks are dropped


@pytest.mark.asyncio
async def test_upsert_updates_text_of_an_existing_position(repository, db_session) -> None:
    await repository.upsert_blocks(
        "doc-1",
        blocks_from_parse_result(make_parse_result(), document_id="doc-1", pipeline_version="1.0.0"),
    )
    await db_session.commit()

    changed = make_parse_result()
    changed.content_blocks[1]["text"] = "Paciente de 49 anos com diabetes neonatal."
    await repository.upsert_blocks(
        "doc-1",
        blocks_from_parse_result(changed, document_id="doc-1", pipeline_version="1.0.1"),
    )
    await db_session.commit()

    rows = await repository.get_blocks("doc-1")
    assert len(rows) == 5
    updated = next(row for row in rows if row.block_index == 1 and row.page_number == 1)
    assert updated.text.startswith("Paciente de 49 anos")
    assert updated.pipeline_version == "1.0.1"


@pytest.mark.asyncio
async def test_get_block_returns_one_row_by_id(repository, db_session) -> None:
    await repository.upsert_blocks(
        "doc-1",
        blocks_from_parse_result(make_parse_result(), document_id="doc-1", pipeline_version="1.0.0"),
    )
    await db_session.commit()

    block = await repository.get_block(block_id_for("doc-1", 2, 1))
    missing = await repository.get_block("nope")

    assert block is not None
    assert block.page_number == 2
    assert block.section_heading == "Discussão"
    assert missing is None


def test_blocks_carry_heading_bbox_and_source_hash() -> None:
    blocks = blocks_from_parse_result(make_parse_result(), document_id="doc-1", pipeline_version="1.0.0")

    assert [block.block_type for block in blocks] == ["title", "text", "text", "title", "table"]
    assert blocks[1].section_heading == "Relato de Caso"
    assert blocks[1].bbox == {"x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0} or blocks[1].bbox is None
    assert blocks[0].bbox == {"x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}
    assert blocks[-1].section_heading == "Discussão"
    assert blocks[-1].text.startswith("<table>")
    assert len({block.source_hash for block in blocks}) == 1
    assert blocks[1].block_id == block_id_for("doc-1", 1, 1)


def test_page_level_fallback_when_parser_has_no_blocks() -> None:
    blocks = blocks_from_parse_result(
        make_parse_result(blocks=[]),
        document_id="doc-1",
        pipeline_version="1.0.0",
    )

    assert [block.page_number for block in blocks] == [1, 2]
    assert all(block.block_type == "text" for block in blocks)


@pytest.mark.asyncio
async def test_parse_service_save_blocks_uses_the_sink(db_session) -> None:
    from src.core.tools.parsing.service import ParseDocumentService

    class _Orchestrator:
        async def parse(self, pdf_path: str) -> ParseResult:  # pragma: no cover - unused
            raise NotImplementedError

    service = ParseDocumentService(orchestrator=_Orchestrator())
    repository = DocumentBlockRepository(db_session)

    saved = await service.save_blocks(
        make_parse_result(),
        document_id="doc-1",
        repository=repository,
        pipeline_version="1.0.0",
    )
    await db_session.commit()

    assert [block.block_id for block in saved] == [block.block_id for block in await repository.get_blocks("doc-1")]
