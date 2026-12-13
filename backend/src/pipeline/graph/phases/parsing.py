"""Parsing adapter: document parsing (MinerU).

Raises classified errors for orchestrator-level retry decisions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import aiofiles
from loguru import logger

from src.runs.contracts import (
    ParseOutput,
    PipelineGraphState,
    PermanentPhaseError,
    build_retryable_errors,
    classify_phase_error,
)
from src.core.tools.parsing.contracts import DocumentMetadata, PageContent, ParseResult
from src.pipeline.graph.phases.lifecycle import begin_phase, complete_phase

if TYPE_CHECKING:
    from src.core.tools.parsing.blocks import ParsedBlockStore
    from src.pipeline.skills.parsing import ParsingSkill

_RETRYABLE_ERRORS = build_retryable_errors()


class ParsingAdapter:
    """Thin adapter wrapping ParseDocumentService.

    When ``state.pre_parsed_markdown`` is set (uploaded directly or produced
    by Phase 1 acquisition), skips MinerU entirely and constructs ParseOutput
    from the provided markdown text.
    """

    def __init__(
        self,
        parse_service: ParsingSkill,
        block_store: "ParsedBlockStore | None" = None,
    ):
        self._parse = parse_service
        self._block_store = block_store

    async def run(self, state: PipelineGraphState) -> PipelineGraphState:
        """Execute Phase 2: parse document into markdown + metadata.

        Returns updated state with parsing_output set on success.
        Raises RetryablePhaseError or PermanentPhaseError on failure.
        """
        logger.info(
            "Phase 2 started: run={}, pre_parsed={}",
            state.processing_run_id,
            state.pre_parsed_markdown is not None,
        )

        begin_phase(state, 2)

        try:
            # Fast path: pre-parsed markdown bypasses MinerU entirely
            if state.pre_parsed_markdown:
                state = await self._build_from_pre_parsed(state)
                return state

            if state.acquisition_output is None or not state.acquisition_output.pdf_path:
                raise PermanentPhaseError(
                    "Phase 1 output with a PDF path not found in state",
                    phase=2,
                )
            pdf_path = state.acquisition_output.pdf_path

            # Parse document — use absolute path to survive CWD changes.
            # ``parsing.py`` sits four levels below the app root
            # (``<root>/src/pipeline/graph/phases``), so the default data
            # directory stays ``<root>/data/pipeline`` as before the move.
            _backend_root = Path(__file__).resolve().parents[5]
            output_dir = str(_backend_root / "data" / "pipeline" / state.processing_run_id / "parsing")
            parse_result = await self._parse.parse_local_files_and_save(
                file_paths=[pdf_path],
                output_dir=output_dir,
            )

            # Extract parsed output paths (B4 fix: correct field names)
            if not parse_result.saved_files:
                raise PermanentPhaseError(
                    "Phase 2 parsing produced no output files (document may have been "
                    "rejected by the parser, e.g. page-limit exceeded)",
                    phase=2,
                )
            first_file = list(parse_result.saved_files.values())[0]

            state.parsing_output = ParseOutput(
                md_path=str(first_file.md_path),
                metadata_path=str(first_file.metadata_path),
                output_dir=str(first_file.output_dir),
                images_dir=str(first_file.images_dir) if first_file.images_dir else None,
            )

            parsed_document = next(
                iter(parse_result.parse_result.results.values()),
                None,
            )
            pages_count: int | None = None
            blocks_count: int | None = None
            characters: int | None = None
            parser_used: str | None = None
            if parsed_document is not None:
                pages_count = len(parsed_document.pages)
                blocks_count = len(parsed_document.content_blocks)
                characters = len(parsed_document.full_markdown)
                parser_used = str(getattr(parsed_document.parser_used, "value", parsed_document.parser_used))
            else:
                try:
                    metadata = json.loads(Path(first_file.metadata_path).read_text(encoding="utf-8"))
                    pages_count = len(metadata.get("pages") or [])
                    blocks_count = len(metadata.get("content_blocks") or [])
                    characters = len(Path(first_file.md_path).read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
            if parsed_document is not None:
                await self._persist_blocks(state, parsed_document)
            complete_phase(
                state,
                2,
                summary={
                    "pages": pages_count,
                    "blocks": blocks_count,
                    "characters": characters,
                    "parser": parser_used,
                },
            )

            logger.info("Phase 2 completed: run={}", state.processing_run_id)
            return state

        except Exception as e:
            classify_phase_error(2, e, _RETRYABLE_ERRORS)

    async def _persist_blocks(self, state: PipelineGraphState, result) -> None:
        """Store parsed blocks as fact anchors; never fail the phase for it."""
        if self._block_store is None:
            return
        try:
            count = await self._block_store.save_blocks(document_id=state.source_document_id, result=result)
        except Exception as exc:  # noqa: BLE001 - anchors are derived data, not parse output
            logger.warning(
                "Phase 2 block anchors not persisted for run={}: {}",
                state.processing_run_id,
                exc,
            )
            return
        logger.debug("Phase 2 block anchors persisted: run={}, blocks={}", state.processing_run_id, count)

    async def _build_from_pre_parsed(
        self,
        state: PipelineGraphState,
    ) -> PipelineGraphState:
        """Construct ParseOutput from pre-parsed markdown, skipping MinerU."""
        markdown_text = state.pre_parsed_markdown
        if markdown_text is None:
            raise PermanentPhaseError("pre-parsed markdown missing from state", phase=2)

        backend_root = Path(__file__).resolve().parents[5]
        output_dir = backend_root / "data" / "pipeline" / state.processing_run_id / "parsing"
        output_dir.mkdir(parents=True, exist_ok=True)

        md_path = output_dir / "output.md"
        meta_path = output_dir / "metadata.json"

        # Write markdown
        async with aiofiles.open(str(md_path), "w") as f:
            await f.write(markdown_text)

        # Extract title from first markdown heading (# Title)
        title: str | None = None
        for line in markdown_text.split("\n"):
            line = line.strip()
            if line.startswith("# "):
                title = line[2:].strip() or None
                break

        # Construct metadata JSON compatible with Phase 3 expectations
        metadata = {
            "total_pages": 1,
            "title": title,
            "authors": [],
            "abstract_text": None,
            "pages": [
                {
                    "page_number": 1,
                    "markdown": markdown_text,
                    "figures": [],
                    "tables": [],
                }
            ],
            "content_blocks": [],
        }
        async with aiofiles.open(str(meta_path), "w") as f:
            await f.write(json.dumps(metadata, indent=2))

        state.parsing_output = ParseOutput(
            md_path=str(md_path),
            metadata_path=str(meta_path),
            output_dir=str(output_dir),
            images_dir=None,
        )
        await self._persist_blocks(
            state,
            ParseResult(
                metadata=DocumentMetadata(total_pages=1, title=title),
                pages=[PageContent(page_number=1, markdown=markdown_text)],
                parser_used="unknown",
            ),
        )

        complete_phase(
            state,
            2,
            summary={
                "source": "pre_parsed_markdown",
                "pages": 1,
                "blocks": 0,
                "characters": len(markdown_text),
            },
        )

        logger.info(
            "Phase 2 completed (pre-parsed): run={}, {} chars",
            state.processing_run_id,
            len(markdown_text),
        )
        return state
