"""Tests for Phase 2 adapter (document parsing)."""

import json
import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from src.runs.contracts import (
    PipelineGraphState,
    PipelineMode,
    SourceType,
    ParseOutput,
    PhaseStatus,
    AcquisitionOutput,
    PermanentPhaseError,
    RetryablePhaseError,
)
from src.pipeline.graph.phases.parsing import ParsingAdapter


@pytest.fixture
def sample_state(tmp_path) -> PipelineGraphState:
    return PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        acquisition_output=AcquisitionOutput(pdf_path=str(tmp_path / "test.pdf")),
    )


def _make_parse_result():
    from src.core.tools.parsing.contracts import (
        MinerULocalBatchSaveResult,
        MinerULocalBatchParseResult,
        MinerUBatchStatus,
        SavedFiles,
    )

    return MinerULocalBatchSaveResult(
        batch_id="batch-1",
        parse_result=MinerULocalBatchParseResult(
            batch_id="batch-1",
            status=MinerUBatchStatus(batch_id="batch-1"),
            results={},
        ),
        saved_files={
            "test.pdf": SavedFiles(
                md_path=Path("/tmp/test.md"),
                metadata_path=Path("/tmp/test.json"),
                output_dir=Path("/tmp/output"),
                created_at=datetime.now(),
                images_dir=Path("/tmp/images"),
            )
        },
    )


@pytest.mark.asyncio
async def test_parsing_adapter_success(sample_state: PipelineGraphState):
    """Phase 2 adapter parses the Phase 1 PDF and writes the parsing output dir."""
    mock_parse = MagicMock()
    mock_parse.parse_local_files_and_save = AsyncMock(return_value=_make_parse_result())

    adapter = ParsingAdapter(parse_service=mock_parse)

    result_state = await adapter.run(sample_state)

    assert result_state.parsing_output is not None
    assert isinstance(result_state.parsing_output, ParseOutput)
    assert result_state.parsing_output.md_path == "/tmp/test.md"
    assert result_state.parsing_output.metadata_path == "/tmp/test.json"
    assert result_state.parsing_output.images_dir == "/tmp/images"
    assert result_state.parsing_status.status == PhaseStatus.COMPLETED

    mock_parse.parse_local_files_and_save.assert_awaited_once()
    kwargs = mock_parse.parse_local_files_and_save.call_args.kwargs
    assert kwargs["file_paths"] == [sample_state.acquisition_output.pdf_path]
    agent = Path(__file__).resolve().parents[2]
    assert Path(kwargs["output_dir"]) == agent / "data/pipeline" / sample_state.processing_run_id / "parsing"


@pytest.mark.asyncio
async def test_parsing_adapter_raises_permanent_without_acquisition_output(sample_state: PipelineGraphState):
    """Phase 2 adapter raises PermanentPhaseError when Phase 1 produced no PDF."""
    state = sample_state.model_copy(update={"acquisition_output": AcquisitionOutput(pdf_path="")})

    mock_parse = MagicMock()
    adapter = ParsingAdapter(parse_service=mock_parse)

    with pytest.raises(PermanentPhaseError, match="Phase 1 output"):
        await adapter.run(state)
    mock_parse.parse_local_files_and_save.assert_not_called()


@pytest.mark.asyncio
async def test_parsing_adapter_raises_permanent_when_no_saved_files(sample_state: PipelineGraphState):
    """Phase 2 adapter raises PermanentPhaseError when parsing produced no output."""
    from src.core.tools.parsing.contracts import (
        MinerULocalBatchSaveResult,
        MinerULocalBatchParseResult,
        MinerUBatchStatus,
    )

    mock_parse = MagicMock()
    mock_parse.parse_local_files_and_save = AsyncMock(
        return_value=MinerULocalBatchSaveResult(
            batch_id="batch-1",
            parse_result=MinerULocalBatchParseResult(
                batch_id="batch-1",
                status=MinerUBatchStatus(batch_id="batch-1"),
                results={},
            ),
            saved_files={},
        )
    )

    adapter = ParsingAdapter(parse_service=mock_parse)

    with pytest.raises(PermanentPhaseError, match="no output files"):
        await adapter.run(sample_state)


@pytest.mark.asyncio
async def test_parsing_adapter_raises_retryable_on_mineru_timeout(sample_state: PipelineGraphState):
    """Phase 2 adapter raises RetryablePhaseError on MinerU timeout."""
    from src.core.tools.parsing.exceptions import (
        MinerUTimeoutError,
    )

    mock_parse = MagicMock()
    mock_parse.parse_local_files_and_save = AsyncMock(side_effect=MinerUTimeoutError(total_timeout=120.0))

    adapter = ParsingAdapter(parse_service=mock_parse)

    with pytest.raises(RetryablePhaseError, match="timed out"):
        await adapter.run(sample_state)


@pytest.mark.asyncio
async def test_parsing_adapter_writes_pre_parsed_markdown(tmp_path, monkeypatch):
    """Phase 2 adapter writes pre-parsed markdown as output.md + metadata.json."""
    monkeypatch.setattr("src.pipeline.graph.phases.parsing.PIPELINE_DATA_ROOT", tmp_path)
    markdown = "# Rett Syndrome Study\n\nMECP2 c.473C>T pathogenic variant in proband."
    state = PipelineGraphState(
        processing_run_id="run-pre-parsed",
        source_document_id="doc-pre",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pre_parsed_markdown=markdown,
    )

    mock_parse = MagicMock()
    mock_parse.parse_local_files_and_save = AsyncMock()

    adapter = ParsingAdapter(parse_service=mock_parse)

    result = await adapter.run(state)

    # MinerU is bypassed entirely for pre-parsed markdown
    mock_parse.parse_local_files_and_save.assert_not_called()

    assert result.parsing_output is not None
    assert result.parsing_output.md_path.endswith("output.md")
    assert Path(result.parsing_output.md_path).is_relative_to(tmp_path)
    assert result.parsing_status.status == PhaseStatus.COMPLETED
    assert result.parsing_status.summary is not None
    assert result.parsing_status.summary["pages"] == 1
    assert result.parsing_status.summary["characters"] == len(markdown)

    written = Path(result.parsing_output.md_path).read_text(encoding="utf-8")
    assert "MECP2 c.473C>T" in written

    meta = json.loads(Path(result.parsing_output.metadata_path).read_text(encoding="utf-8"))
    assert meta["title"] == "Rett Syndrome Study"
    assert meta["pages"][0]["markdown"] == markdown
