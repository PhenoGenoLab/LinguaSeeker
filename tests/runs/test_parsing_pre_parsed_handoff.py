"""Test the pre-parsed markdown handoff across Phase 1 and Phase 2.

With pre-parsed markdown set on the state:
- AcquisitionAdapter (acquisition) is SKIPPED and produces no PDF path.
- ParsingAdapter (parsing) writes the canonical output.md + metadata.json
  without invoking MinerU.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.runs.contracts import PhaseStatus, PipelineGraphState, PipelineMode, SourceType
from src.pipeline.graph.phases.acquisition import AcquisitionAdapter
from src.pipeline.graph.phases.parsing import ParsingAdapter

MARKDOWN = "# Title\n\nMECP2 c.473C>T pathogenic variant in proband."


@pytest.fixture
def state() -> PipelineGraphState:
    return PipelineGraphState(
        processing_run_id="run-pre-parsed",
        source_document_id="doc-pre",
        mode=PipelineMode.FULL,
        source_type=SourceType.ONLINE,
        query="MECP2 Rett",
        pre_parsed_markdown=MARKDOWN,
    )


@pytest.mark.asyncio
async def test_acquisition_skipped_with_pre_parsed_markdown(state):
    """AcquisitionAdapter marks acquisition SKIPPED and sets an empty pdf_path."""
    mock_acquisition = MagicMock()
    mock_acquisition.acquire = AsyncMock()

    adapter = AcquisitionAdapter(acquisition_service=mock_acquisition)

    result = await adapter.run(state)

    mock_acquisition.acquire.assert_not_called()
    assert result.acquisition_status.status == PhaseStatus.SKIPPED
    assert result.acquisition_status.summary == {"reason": "pre_parsed_markdown"}
    assert result.acquisition_output is not None
    assert result.acquisition_output.pdf_path == ""


@pytest.mark.asyncio
async def test_parsing_writes_pre_parsed_markdown_without_mineru(state, tmp_path, monkeypatch):
    """ParsingAdapter consumes the markdown directly, skipping MinerU."""
    monkeypatch.setattr("src.pipeline.graph.phases.parsing.PIPELINE_DATA_ROOT", tmp_path)
    mock_parse = MagicMock()
    mock_parse.parse_local_files_and_save = AsyncMock()

    adapter = ParsingAdapter(parse_service=mock_parse)

    result = await adapter.run(state)

    mock_parse.parse_local_files_and_save.assert_not_called()
    assert result.parsing_status.status == PhaseStatus.COMPLETED
    assert result.parsing_output is not None
    assert result.parsing_output.md_path.endswith("output.md")
    assert Path(result.parsing_output.md_path).is_relative_to(tmp_path)

    written = Path(result.parsing_output.md_path).read_text(encoding="utf-8")
    assert "MECP2 c.473C>T" in written

    # Title is extracted from the first "# " heading into metadata.json
    meta = json.loads(Path(result.parsing_output.metadata_path).read_text(encoding="utf-8"))
    assert meta["title"] == "Title"
