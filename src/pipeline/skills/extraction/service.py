"""Public facade for the source fact chain (Phase 3 cutover).

The pipeline calls ``SourceFactChainService.run`` once per parsed document.
The service owns configuration, provider construction and artifact writing;
stage semantics stay in ``runner`` and ``core``.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.core.tools.extraction.contracts import DualEvidenceExtractionResult

from src.core.adapters.mcp.registry import build_memory_client
from src.core.adapters.mcp.reme.client import MemoryClient
from src.core.shared.tools.fact_chain.contracts import (
    DEFAULT_FIELD_REGISTRY_VERSION,
    ChainConfig,
    ChainRun,
    PromptVersions,
    SourceDocument,
    canonical_json,
    sha256_text,
)
from src.core.tools.extraction.domain.catalog import assert_registry_catalog_alignment
from src.core.tools.extraction.projection import project_dual_result, supported_facts
from src.core.tools.fact_chain.contracts import allowed_fields_for
from src.core.tools.fact_chain.events.event_builder import ClinicalEvent, EventBuilder
from src.core.tools.fact_chain.events.timeline_builder import EventRelation, Timeline, TimelineBuilder
from src.core.tools.fact_chain.validation.conflict_detector import ConflictDetector, SourceConflict
from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor
from src.core.tools.fact_chain.rules.gene import HGNCIndex, builtin_hgnc_index, load_hgnc_index
from src.pipeline.skills.extraction.prompts import PRESENTATION_VERSION, current_prompt_versions
from src.pipeline.skills.extraction.runner import ChainRunner
from src.pipeline.runtime.llm import Provider
from src.utils.paths import REPO_ROOT

DEFAULT_WINDOW_CHARS = 4000
DEFAULT_WINDOW_OVERLAP = 200
# Official HGNC download; absent by default, in which case the bootstrap index is used.
HGNC_SEED_PATH = REPO_ROOT / "database" / "seeds" / "hgnc_complete_set.tsv"


@dataclass(frozen=True)
class ChainArtifacts:
    """Paths and counts written for one document's chain run."""

    run_json: str
    facts_jsonl: str
    verifications_jsonl: str
    english_jsonl: str
    bilingual_jsonl: str
    events_jsonl: str
    event_relations_jsonl: str
    conflicts_jsonl: str
    event_count: int = 0
    relation_count: int = 0
    conflict_count: int = 0
    # Domain values for the database writer; the JSONL files stay authoritative.
    timeline: Timeline | None = None
    conflicts: tuple[SourceConflict, ...] = ()


def _build_provider(cfg: Any, memory: MemoryClient) -> Provider:
    """Every fact-chain stage is an AgentScope skill. There is no chat-model fallback."""
    from src.pipeline.skills.extraction.extract import ExtractSkill, StageAgentProvider
    from src.pipeline.skills.extraction.verify import VerifySkill
    from src.pipeline.skills.translation.skill import TranslateSkill

    top_k = getattr(getattr(getattr(cfg, "pipeline", None), "memory", None), "top_k", 5)
    return StageAgentProvider(
        {
            "extract": ExtractSkill(cfg, memory=memory, top_k=top_k),
            "verify": VerifySkill(cfg),
            "translate": TranslateSkill(cfg),
        }
    )


class SourceFactChainService:
    """Runs window -> extract -> verify -> fact-English -> bilingual rows."""

    def __init__(
        self,
        cfg: Any,
        *,
        provider: Provider | None = None,
        window_chars: int = DEFAULT_WINDOW_CHARS,
        window_overlap: int = DEFAULT_WINDOW_OVERLAP,
        max_provider_calls: int = 0,
        memory: MemoryClient | None = None,
    ):
        self._cfg = cfg
        self._memory = memory if memory is not None else build_memory_client(cfg)
        self._provider = provider if provider is not None else _build_provider(cfg, self._memory)
        self._window_chars = window_chars
        self._window_overlap = window_overlap
        self._max_provider_calls = max_provider_calls
        self._config: ChainConfig | None = None
        self._rule_extractor: RuleExtractor | None = None

    @property
    def config(self) -> ChainConfig:
        if self._config is None:
            cfg = self._cfg
            registry_version = self.field_registry_version
            allowed_field_ids = allowed_fields_for(registry_version)
            assert_registry_catalog_alignment(allowed_field_ids, registry_version)
            self._config = ChainConfig(
                extract_model=cfg.llm.model,
                verify_model=cfg.reasoning.model or cfg.llm.model,
                translate_model=cfg.llm.model,
                window_chars=self._window_chars,
                window_overlap=self._window_overlap,
                max_provider_calls=self._max_provider_calls,
                field_registry_version=registry_version,  # type: ignore[arg-type]
                allowed_field_ids=allowed_field_ids,
                rule_short_circuit=bool(getattr(cfg, "fact_chain_rule_short_circuit", False)),
            )
        return self._config

    @property
    def field_registry_version(self) -> str:
        """Registry the run allows; application settings default to v2."""
        return getattr(self._cfg, "fact_chain_field_registry", DEFAULT_FIELD_REGISTRY_VERSION)

    @property
    def prompt_versions(self) -> PromptVersions:
        """Prompt/presentation identities that a persisted run must match."""
        return current_prompt_versions(
            PRESENTATION_VERSION,
            field_registry_version=self.field_registry_version,
        )

    def reuse_blocker(self, run: ChainRun | None, *, source_hash: str) -> str | None:
        """Return why a persisted run cannot be reused, or ``None`` if it can.

        Reuse requires the same source bytes, the same chain configuration and
        the same prompt/presentation versions. Runs with zero facts are never
        reused: an empty provider reply may be a transient extraction accident
        and must be retryable.
        """
        if run is None:
            return "missing"
        if run.source_hash != source_hash:
            return "source_hash_changed"
        if run.config != self.config:
            return "config_changed"
        if run.prompt_versions != self.prompt_versions:
            return "prompt_version_changed"
        if not run.facts:
            return "empty_run"
        return None

    def build_document(self, *, document_id: str, text: str, language: str) -> SourceDocument:
        return SourceDocument(
            document_id=document_id,
            text=text,
            language=language or "unknown",
            source_hash=sha256_text(text),
        )

    def run(self, document: SourceDocument) -> ChainRun:
        run = ChainRunner(self._provider, self.config, rule_extractor=self.rule_extractor).run(document)
        self._remember(run)
        return run

    @property
    def rule_extractor(self) -> RuleExtractor:
        """Deterministic rule engine bound to this run's field registry."""
        if self._rule_extractor is None:
            self._rule_extractor = RuleExtractor(
                hgnc_index=_hgnc_index(),
                allowed_field_ids=self.config.allowed_field_ids,
                short_circuit=self.config.rule_short_circuit,
                field_registry_version=self.config.field_registry_version,
            )
        return self._rule_extractor

    def _remember(self, run: ChainRun) -> None:
        """Best-effort run summary; counts and field ids only, never raw text."""
        labels: dict[str, int] = {}
        for verification in run.verifications:
            key = verification.label.value
            labels[key] = labels.get(key, 0) + 1
        summary = canonical_json(
            {
                "language": run.language,
                "windows": len(run.windows),
                "facts": len(run.facts),
                "field_ids": sorted({fact.field_id for fact in run.facts}),
                "verifications": labels,
                "rejections": sorted({rejection.reason for rejection in run.rejections}),
                "prompt_versions": run.prompt_versions.model_dump() if run.prompt_versions else {},
            }
        )
        receipt = self._memory.auto_memory(session_id=run.document_id, text=summary)
        if not receipt.accepted:
            from loguru import logger

            logger.debug("run memory not written: {}", receipt.detail)

    async def run_async(self, document: SourceDocument) -> ChainRun:
        """Run the synchronous model chain without blocking the event loop."""
        return await asyncio.to_thread(self.run, document)

    def write_outputs(self, run: ChainRun, out_dir: str | Path) -> ChainArtifacts:
        """Write every artifact set, including the derived timeline and conflicts.

        A crash between files must be recoverable on retry, so the whole set is
        rewritten on every attempt rather than appended to.
        """
        directory = Path(out_dir)
        directory.mkdir(parents=True, exist_ok=True)
        run_path = directory / "chain_run.json"
        facts_path = directory / "facts.jsonl"
        verifications_path = directory / "verifications.jsonl"
        english_path = directory / "english.jsonl"
        bilingual_path = directory / "bilingual.jsonl"
        events_path = directory / "events.jsonl"
        relations_path = directory / "event_relations.jsonl"
        conflicts_path = directory / "conflicts.jsonl"

        events = EventBuilder().build(run.facts)
        timeline = TimelineBuilder().build(events)
        conflicts = ConflictDetector().detect(run.facts, timeline.events)

        run_path.write_text(run.model_dump_json(indent=2), encoding="utf-8")
        _write_jsonl(facts_path, [fact.model_dump(mode="json") for fact in run.facts])
        _write_jsonl(verifications_path, [item.model_dump(mode="json") for item in run.verifications])
        _write_jsonl(english_path, [view.model_dump(mode="json") for view in run.english])
        _write_jsonl(bilingual_path, [row.model_dump(mode="json") for row in run.bilingual_rows()])
        _write_jsonl(events_path, [_event_row(event) for event in timeline.events])
        _write_jsonl(relations_path, [_relation_row(relation) for relation in timeline.relations])
        _write_jsonl(conflicts_path, [_conflict_row(conflict) for conflict in conflicts])
        return ChainArtifacts(
            run_json=str(run_path),
            facts_jsonl=str(facts_path),
            verifications_jsonl=str(verifications_path),
            english_jsonl=str(english_path),
            bilingual_jsonl=str(bilingual_path),
            events_jsonl=str(events_path),
            event_relations_jsonl=str(relations_path),
            conflicts_jsonl=str(conflicts_path),
            event_count=len(timeline.events),
            relation_count=len(timeline.relations),
            conflict_count=len(conflicts),
            timeline=timeline,
            conflicts=tuple(conflicts),
        )

    def project_dual_result(
        self,
        run: ChainRun,
        *,
        extraction_target: Any | None = None,
        page_ranges: list[tuple[int, int, int]] | None = None,
        target_gene: str = "",
        target_disease: str = "",
        target_variant: str = "",
    ) -> DualEvidenceExtractionResult:
        return project_dual_result(
            run,
            extraction_target=extraction_target,
            page_ranges=page_ranges,
            target_gene=target_gene,
            target_disease=target_disease,
            target_variant=target_variant,
        )

    @staticmethod
    def supported_fact_count(run: ChainRun) -> int:
        return len(supported_facts(run))


def _hgnc_index() -> HGNCIndex:
    """Load the HGNC seed once per service; fall back to the bootstrap symbols."""
    if not HGNC_SEED_PATH.exists():
        return builtin_hgnc_index()
    try:
        return load_hgnc_index(HGNC_SEED_PATH)
    except (OSError, ValueError) as exc:
        from loguru import logger

        logger.warning("HGNC seed unusable ({}); using bootstrap gene symbols", exc)
        return builtin_hgnc_index()


def _event_row(event: ClinicalEvent) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "event_type": event.event_type.value,
        "subject_id": event.subject_id,
        "fact_ids": list(event.fact_ids),
        "time": (
            {
                "type": event.time.type,
                "value": event.time.value,
                "anchor_event_id": event.time.anchor_event_id,
            }
            if event.time is not None
            else None
        ),
        "description": event.description,
    }


def _relation_row(relation: EventRelation) -> dict[str, Any]:
    return {
        "source_event_id": relation.source_event_id,
        "target_event_id": relation.target_event_id,
        "relation": relation.relation.value,
    }


def _conflict_row(conflict: SourceConflict) -> dict[str, Any]:
    return {
        "conflict_id": conflict.conflict_id,
        "document_id": conflict.document_id,
        "conflict_type": conflict.conflict_type.value,
        "status": conflict.status,
        "detail": conflict.detail,
        "claims": [
            {
                "fact_id": claim.fact_id,
                "field_id": claim.field_id,
                "raw_value": claim.raw_value,
                "quote": claim.quote,
                "span": list(claim.span),
                "polarity": claim.polarity,
                "scope": claim.scope,
            }
            for claim in conflict.claims
        ],
    }


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


__all__ = ["ChainArtifacts", "SourceFactChainService"]
