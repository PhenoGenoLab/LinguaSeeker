"""Fact-chain adapter: source windows -> extraction -> verification -> fact English.

The approved route is a single source-fact chain. Phase 3 also produces a
full-document English translation for the bilingual reader; the translation is
presentation-only and never becomes extraction input. Fact-level English views
remain the authoritative extraction projection.

Outputs per document:
- ``original.json`` / ``translated.json`` for the bilingual render layer
- ``chain_run.json`` and JSONL artifacts (facts, verifications, English views,
  bilingual rows)
- ``extraction_result.json`` as a dual-track projection for Phase 4
  standardization: original track = source value, translated track = fact English
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from urllib.parse import urlparse

import aiofiles
from loguru import logger

from src.ports.fact_chain import FactChainWriter
from src.runs.contracts import (
    PermanentPhaseError,
    PipelineGraphState,
    SkipStandardizationReason,
    TranslationExtractionOutput,
    build_retryable_errors,
    classify_phase_error,
)
from src.pipeline.graph.phases.lifecycle import begin_phase, complete_phase
from src.utils.paths import PIPELINE_DATA_ROOT
from src.core.tools.translation.quality import compute_translation_quality
from src.core.tools.translation.translate.language_detector import detect_language
from src.pipeline.skills.extraction.service import SourceFactChainService
from src.core.shared.tools.fact_chain.contracts import ChainRun, sha256_text
from src.core.tools.extraction.projection import project_dual_result
from src.pipeline.runtime.llm import ProviderError

_RETRYABLE_ERRORS = build_retryable_errors() + (ProviderError,)


def _join_pages(pages: list[dict]) -> tuple[str, list[tuple[int, int, int]]]:
    """Join page markdown exactly as ``ParseResult.full_markdown`` does.

    Returns the source text and ``(start, end, page_number)`` ranges so source
    spans can be attributed to a page without re-reading blocks.
    """
    parts: list[str] = []
    ranges: list[tuple[int, int, int]] = []
    cursor = 0
    for index, page in enumerate(pages, start=1):
        markdown = str(page.get("markdown", "") or "")
        page_number = int(page.get("page_number", index) or index)
        if parts:
            cursor += 2  # "\n\n" separator
        ranges.append((cursor, cursor + len(markdown), page_number))
        parts.append(markdown)
        cursor += len(markdown)
    return "\n\n".join(parts), ranges


def _blocks_for_render(content_blocks: list[dict], text: str, ranges: list[tuple[int, int, int]]) -> list[dict]:
    """Return MinerU blocks when present, otherwise a page-level fallback."""
    if content_blocks:
        return content_blocks
    blocks: list[dict] = []
    for start, end, page in ranges:
        page_text = text[start:end]
        if page_text.strip():
            blocks.append({"type": "text", "page_idx": page - 1, "text": page_text})
    return blocks


def _translation_identity() -> tuple[str | None, str | None]:
    """Return (provider host, model) without exposing credentials."""
    try:
        from src.core.config import get_config

        cfg = get_config().translation
        base_url = cfg.remote_base_url or cfg.base_url
        provider = urlparse(base_url).netloc or base_url or None
        model = cfg.remote_model or cfg.model or None
        return provider, model
    except Exception:
        return None, None


def _load_chain_run(path: Path) -> ChainRun | None:
    try:
        return ChainRun.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class FactChainAdapter:
    """Run the source fact chain over the Phase 2 parsed document."""

    def __init__(
        self,
        chain_service: SourceFactChainService,
        output_root: Path | None = None,
        translation_service=None,
        fact_store: "FactChainWriter | None" = None,
    ):
        self._chain = chain_service
        self._output_root = output_root
        self._translation_service = translation_service
        self._fact_store = fact_store

    def _get_translation_service(self):
        """Lazily build the dedicated full-document translation service."""
        if self._translation_service is None:
            from src.core.config import get_config
            from src.pipeline.skills.translation.api import TranslationService

            self._translation_service = TranslationService(cfg=get_config())
        return self._translation_service

    async def _persist_timeline(self, state: PipelineGraphState, artifacts) -> None:
        """Store events and conflicts for Review; never fail Phase 3 for it."""
        if self._fact_store is None:
            return
        try:
            await self._fact_store.save_timeline(
                document_id=state.source_document_id,
                timeline=artifacts.timeline,
                conflicts=artifacts.conflicts,
            )
        except Exception as exc:  # noqa: BLE001 - derived data, JSONL files remain authoritative
            logger.warning(
                "Phase 3 timeline not persisted for run={}: {}",
                state.processing_run_id,
                exc,
            )

    async def _translate_full_document(
        self,
        pages: list[dict],
        content_blocks: list[dict],
    ):
        """Translate the complete source document to English."""
        service = self._get_translation_service()
        return await service.run(pages, content_blocks=content_blocks)

    async def run(self, state: PipelineGraphState, *, force_rebuild: bool = False) -> PipelineGraphState:
        """Execute Phase 3 and persist the chain artifacts for Phase 4 and display.

        A persisted run is reused only when its source hash, chain config and
        prompt versions all match. Pass ``force_rebuild=True`` to ignore any
        persisted run and call the provider again.
        """
        logger.info("Phase 3 started: run={}", state.processing_run_id)
        begin_phase(state, 3)

        try:
            if state.parsing_output is None:
                raise PermanentPhaseError("Phase 2 output not found in state", phase=3)

            async with aiofiles.open(state.parsing_output.metadata_path, encoding="utf-8") as handle:
                parse_data = json.loads(await handle.read())
            pages = parse_data.get("pages", []) or []
            content_blocks = parse_data.get("content_blocks", []) or []

            source_text, page_ranges = _join_pages(pages)
            if not source_text.strip():
                source_text = await asyncio.to_thread(Path(state.parsing_output.md_path).read_text, encoding="utf-8")
                page_ranges = [(0, len(source_text), 1)]
            if not source_text.strip():
                raise PermanentPhaseError("Phase 2 produced no document text", phase=3)

            language = detect_language(source_text)
            if language == "unknown":
                language = str(parse_data.get("source_language") or "unknown")

            base = self._output_root
            if base is None:
                base = PIPELINE_DATA_ROOT
            doc_dir = Path(base) / state.processing_run_id / "fact_chain" / state.source_document_id
            doc_dir.mkdir(parents=True, exist_ok=True)

            chain_run_path = doc_dir / "chain_run.json"
            source_hash = sha256_text(source_text)
            run = None if force_rebuild else _load_chain_run(chain_run_path)
            blocker = "force_rebuild" if force_rebuild else self._chain.reuse_blocker(run, source_hash=source_hash)
            if run is not None and blocker is not None:
                logger.info("Phase 3 retry: rebuilding chain run ({})", blocker)
                run = None
            if run is not None:
                logger.info("Phase 3 retry: reusing persisted chain run (facts={})", len(run.facts))
            else:
                document = self._chain.build_document(
                    document_id=state.source_document_id,
                    text=source_text,
                    language=language,
                )
                run = await self._chain.run_async(document)
            # Always rewrite the full artifact set: a crash between
            # chain_run.json and the JSONL files must be recoverable on retry.
            artifacts = self._chain.write_outputs(run, doc_dir)
            await self._persist_timeline(state, artifacts)

            target = state.extraction_target
            dual_result = project_dual_result(
                run,
                extraction_target=target,
                page_ranges=page_ranges,
                target_gene=target.gene_symbol if target else "",
                target_disease=target.disease_name if target else "",
                target_variant=target.primary_variant if target else "",
            )
            extraction_path = doc_dir / "extraction_result.json"
            extraction_path.write_text(dual_result.model_dump_json(indent=2), encoding="utf-8")

            blocks = _blocks_for_render(content_blocks, source_text, page_ranges)
            original_path = doc_dir / "original.json"
            translated_path = doc_dir / "translated.json"
            original_path.write_text(
                json.dumps(
                    {
                        "metadata": {
                            "doc_id": state.source_document_id,
                            "source_language": language,
                            "extraction_route": "source_fact_chain",
                        },
                        "formatted_text": source_text,
                        "blocks": blocks,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            translated_text: str | None = None
            translated_blocks: list[dict] | None = None
            translation_meta: dict[str, object] = {}
            translation_status = "skipped"
            translation_quality = None
            provider, model = _translation_identity()
            if language == "en":
                # Already English: expose the source as the translated reader.
                translated_text = source_text
                translated_blocks = blocks
                translation_meta["translation_skipped"] = "source_already_english"
                translation_status = "not_needed"
                translation_quality = compute_translation_quality(
                    status=translation_status,
                    source_text=source_text,
                    translated_text=source_text,
                    source_blocks=blocks,
                    translated_blocks=blocks,
                    provider=provider,
                    model=model,
                )
            else:
                started = time.perf_counter()
                try:
                    translation_result = await self._translate_full_document(pages, content_blocks)
                    duration = time.perf_counter() - started
                    translated_text = translation_result.translated_english
                    translated_blocks = [block.to_dict() for block in translation_result.translated_blocks]
                    translation_meta["translation_warnings"] = list(translation_result.translation_warnings)
                    translation_meta["block_count"] = len(translated_blocks)
                    translation_status = "completed"
                    translation_quality = compute_translation_quality(
                        status=translation_status,
                        source_text=source_text,
                        translated_text=translated_text,
                        source_blocks=blocks,
                        translated_blocks=translated_blocks,
                        terminology_map=getattr(translation_result, "terminology_map", {}),
                        provider=provider,
                        model=model,
                        duration_seconds=duration,
                        warnings=translation_result.translation_warnings,
                    )
                except Exception as exc:  # translation is presentation-only
                    duration = time.perf_counter() - started
                    translation_status = "failed"
                    error_text = f"{type(exc).__name__}: {exc}"
                    translation_meta["translation_error"] = error_text
                    translation_quality = compute_translation_quality(
                        status=translation_status,
                        source_text=source_text,
                        translated_text="",
                        source_blocks=blocks,
                        translated_blocks=[],
                        provider=provider,
                        model=model,
                        duration_seconds=duration,
                        error=error_text,
                    )
                    logger.warning(
                        "Full-document translation failed for run={}: {}",
                        state.processing_run_id,
                        exc,
                    )

            if translation_quality is not None:
                translation_meta["translation_quality"] = translation_quality.model_dump()
            translation_meta["translation_status"] = translation_status
            translated_path.write_text(
                json.dumps(
                    {
                        "metadata": {
                            "doc_id": state.source_document_id,
                            "source_language": language,
                            **translation_meta,
                        },
                        "formatted_text": translated_text or "",
                        "blocks": translated_blocks or [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            supported = self._chain.supported_fact_count(run)
            if supported == 0:
                state.skip_standardization_reason = SkipStandardizationReason.NOT_RELEVANT
            else:
                # A retry may have produced supported facts after an earlier
                # empty run; a stale NOT_RELEVANT must not skip Phase 4.
                state.skip_standardization_reason = None

            state.fact_chain_output = TranslationExtractionOutput(
                output_dir=str(doc_dir),
                original_json_path=str(original_path),
                translated_json_path=str(translated_path),
                source_language=language,
                extraction_result_path=str(extraction_path),
                original_text=source_text,
                translated_text=translated_text,
                original_blocks=blocks,
                translated_blocks=translated_blocks,
                bilingual_rows_path=str(doc_dir / "bilingual.jsonl"),
                source_facts_path=str(doc_dir / "facts.jsonl"),
                chain_run_path=str(chain_run_path),
                events_path=artifacts.events_jsonl,
                event_relations_path=artifacts.event_relations_jsonl,
                conflicts_path=artifacts.conflicts_jsonl,
            )
            complete_phase(
                state,
                3,
                summary={
                    "route": "source_fact_chain",
                    "windows": len(run.windows),
                    "facts": len(run.facts),
                    "supported_facts": supported,
                    "provider_calls": run.provider_calls,
                    "events": artifacts.event_count,
                    "event_relations": artifacts.relation_count,
                    "conflicts": artifacts.conflict_count,
                    "source_language": language,
                    "full_text_translation": translation_status,
                    "translation": translation_quality.model_dump() if translation_quality else None,
                },
            )
            logger.info(
                "Phase 3 completed: run={}, windows={}, facts={}, supported={}, calls={}",
                state.processing_run_id,
                len(run.windows),
                len(run.facts),
                supported,
                run.provider_calls,
            )
            return state

        except Exception as error:
            classify_phase_error(3, error, _RETRYABLE_ERRORS)
