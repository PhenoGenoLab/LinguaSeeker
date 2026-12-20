"""Orchestration of the source fact chain.

Stages, in order and over the full document: extract (per source window) ->
verify (per window, against the same window) -> translate (presentation fields
only; English-source documents take the passthrough path). Stage order is an
AgentScope SOP. The runner passes typed state; business rules live in ``core``
and model access goes through the ``Provider`` protocol.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from functools import partial
from typing import Any

from loguru import logger

from src.core.shared.tools.fact_chain.contracts import (
    STAGE_NAMES,
    ChainConfig,
    ChainRun,
    DocumentWindow,
    Rejection,
    SourceDocument,
    SourceFact,
    SourceHashMismatch,
    StageName,
    StageOutcome,
    StageProgress,
    VERIFY_LABELS,
    Verification,
    VerificationLabel,
    WindowPlanEntry,
    canonical_json,
    sha256_text,
)
from src.core.shared.tools.fact_chain.core import (
    candidate_to_fact,
    comparison_needle,
    reconcile,
    validate_reply_schema,
)
from src.core.tools.fact_chain.contracts import FactCandidate
from src.core.tools.fact_chain.extraction.llm_fallback import LLMFallbackExtractor, merge_candidates
from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor
from src.core.shared.tools.fact_chain.windowing import chunk_document
from src.pipeline.skills.extraction.prompts import (
    PRESENTATION_VERSION,
    VERIFY_PROMPT,
    VERIFY_PROMPT_VERSION,
    current_prompt_versions,
    extraction_prompt,
    extraction_prompt_version,
    presentation_version_for_registry,
)
from src.pipeline.runtime.llm import Provider, ProviderError
from src.pipeline.runtime.stage_sop import StageAbort
from src.pipeline.skills.translation.stage import TranslationStage
from src.utils.paths import REPO_ROOT


def _agent_revision() -> str | None:
    """Use the image revision or a clean local checkout, never the caller's repository."""
    revision = os.environ.get("AGENT_REVISION", "").strip()
    if not revision and (REPO_ROOT / ".git").exists():
        try:
            changed = subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--untracked-files=normal"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            if changed:
                return None
            revision = subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            return None
    return revision if re.fullmatch(r"[0-9a-f]{40}", revision) else None


class BudgetExhausted(StageAbort):
    """``max_provider_calls`` reached; the run stops with an explicit event."""

    def __init__(self, message: str, run: ChainRun) -> None:
        super().__init__(message)
        self.run = run


class ChainRunner(TranslationStage):
    """Runs extract -> verify -> translate for one document with an injected provider."""

    def __init__(
        self,
        provider: Provider,
        config: ChainConfig,
        *,
        presentation_version: str = PRESENTATION_VERSION,
        rule_extractor: RuleExtractor | None = None,
    ) -> None:
        self.provider = provider
        self.config = config
        registry_version = config.field_registry_version
        self._extract_prompt = extraction_prompt(registry_version)
        self._extract_prompt_version = extraction_prompt_version(registry_version)
        self.presentation_version = presentation_version_for_registry(registry_version, presentation_version)
        # Deterministic rules run before any provider call when configured. The
        # default is ``None`` so callers that only exercise the model path (and
        # their audits) are unchanged; the production service always passes one.
        self._rule_extractor = rule_extractor
        self._llm_fallback = LLMFallbackExtractor()
        self._rule_candidates: dict[int, list[FactCandidate]] = {}
        self._rule_skipped: set[int] = set()

    def run(self, document: SourceDocument, *, manifest_hash: str | None = None) -> ChainRun:
        run = ChainRun(
            document_id=document.document_id,
            agent_revision=_agent_revision(),
            source_hash=document.source_hash,
            language=document.language,
            config=self.config,
            prompt_versions=current_prompt_versions(
                self.presentation_version,
                field_registry_version=self.config.field_registry_version,
            ),
        )
        expected = manifest_hash or document.source_hash
        if document.source_hash != expected or sha256_text(document.text) != document.source_hash:
            run.event(StageName.EXTRACT, "source_hash_mismatch", detail="rejected before any provider call")
            raise SourceHashMismatch(f"{document.document_id}: manifest hash differs; no call made")
        run.event(StageName.EXTRACT, "preflight_ok", detail="source hash matches")

        windows = list(chunk_document(document.text, self.config.window_chars, self.config.window_overlap))
        self._plan_windows(run, windows)
        self._plan_rules(document, windows, run)
        from src.pipeline.runtime.agent import run_coroutine_sync
        from src.pipeline.runtime.stage_sop import CallStep, run_sop

        steps = [
            CallStep(
                stage.value,
                f"Run {stage.value} on every source window.",
                partial(self._run_stage, document, windows, run, stage, action),
            )
            for stage, action in (
                (StageName.EXTRACT, self._extract),
                (StageName.VERIFY, self._verify),
                (StageName.TRANSLATE, self._translate),
            )
        ]
        run_coroutine_sync(
            lambda: run_sop(
                steps,
                name="source_fact_chain",
                description="Extract, verify, then translate presentation fields.",
                content=document.document_id,
            )
        )
        return run

    def _run_stage(
        self,
        document: SourceDocument,
        windows: list[DocumentWindow],
        run: ChainRun,
        stage: StageName,
        action: Any,
    ) -> None:
        for window in windows:
            record = self._stage_record(run, window, stage)
            try:
                outcome, detail = action(document, window, run)
            except BudgetExhausted as exc:
                record.outcome = StageOutcome.FAILURE
                record.detail = f"budget exhausted during {stage.value}"
                raise exc
            record.outcome = outcome
            record.detail = detail

    # -- planning -----------------------------------------------------------

    def _plan_windows(self, run: ChainRun, windows: list[DocumentWindow]) -> None:
        for window in windows:
            run.windows.append(
                WindowPlanEntry(
                    document_id=run.document_id,
                    window_id=window.label,
                    start=window.start_offset,
                    end=window.end_offset,
                )
            )
            for stage in STAGE_NAMES:
                run.stage_progress.append(
                    StageProgress(
                        document_id=run.document_id,
                        window_id=window.label,
                        start=window.start_offset,
                        end=window.end_offset,
                        stage=stage,
                    )
                )

    def _stage_record(self, run: ChainRun, window: DocumentWindow, stage: StageName) -> StageProgress:
        for record in run.stage_progress:
            if record.window_id == window.label and record.stage == stage:
                return record
        raise RuntimeError(f"stage plan missing for {window.label}/{stage.value}")

    # -- stages -------------------------------------------------------------

    def _plan_rules(self, document: SourceDocument, windows: list[DocumentWindow], run: ChainRun) -> None:
        """Run the deterministic pass once, before any provider call."""
        self._rule_candidates = {}
        self._rule_skipped = set()
        if self._rule_extractor is None:
            return
        result = self._rule_extractor.extract(document, windows)
        self._rule_skipped = set(result.skipped_windows)
        for candidate in result.candidates:
            self._rule_candidates.setdefault(candidate.window_id, []).append(candidate)
        run.event(
            StageName.EXTRACT,
            "rule_extraction",
            detail=(
                f"candidates={len(result.candidates)}"
                f" skipped_windows={len(result.skipped_windows)}"
                f" pending_windows={len(result.pending_windows)}"
            ),
        )

    def _extract(self, document: SourceDocument, window: DocumentWindow, run: ChainRun) -> tuple[StageOutcome, str]:
        rule_candidates = self._rule_candidates.get(window.window_id, [])
        if window.window_id in self._rule_skipped:
            added = self._add_candidates(
                run,
                document,
                window,
                [candidate.to_candidate_dict() for candidate in rule_candidates],
            )
            run.event(
                StageName.EXTRACT,
                "rule_covered",
                window_id=window.label,
                detail=f"{added} facts, no provider call",
            )
            return StageOutcome.SUCCESS, f"rule-covered: {added} facts, no provider call"

        fallback = self._llm_fallback.extract_window(window, self._invoke_extract(run, document))
        for rejected in fallback.rejected:
            run.rejections.append(
                Rejection(
                    stage=StageName.EXTRACT,
                    window_id=window.label,
                    reason=rejected.problems[0].split(":", 1)[0],
                    detail=",".join(rejected.problems),
                )
            )
            run.event(
                StageName.EXTRACT,
                "rejected",
                window_id=window.label,
                detail=f"{','.join(rejected.problems)}: {rejected.candidate}",
            )
        error = fallback.errors_by_window.get(window.window_id)
        if error is not None:
            # Rules still contribute when the model fails: the deterministic facts
            # never depend on provider availability.
            self._add_candidates(
                run,
                document,
                window,
                [candidate.to_candidate_dict() for candidate in rule_candidates],
            )
            return StageOutcome.FAILURE, f"provider or schema failure after retries: {error}"

        llm_candidates = list(fallback.candidates_by_window.get(window.window_id, ()))
        # v2 validates subject labels against quotes before deduplicating in _add_candidates.
        if self.config.field_registry_version == "v2":
            merged = [candidate.to_candidate_dict() for candidate in rule_candidates]
            merged.extend(llm_candidates)
        else:
            merged = merge_candidates(rule_candidates, llm_candidates)
        added = self._add_candidates(run, document, window, merged)
        return StageOutcome.SUCCESS, f"{added} facts from {len(merged)} candidates"

    def _invoke_extract(self, run: ChainRun, document: SourceDocument) -> Any:
        """Bind the extract stage's provider call for one run and document."""

        def invoke(window: DocumentWindow) -> tuple[list[dict[str, Any]], str | None]:
            parsed, error = self._call_json(
                run,
                stage=StageName.EXTRACT,
                model_id=self.config.extract_model,
                prompt=self._extract_prompt,
                prompt_version=self._extract_prompt_version,
                payload={
                    "document_id": document.document_id,
                    "language": document.language,
                    "window_id": window.label,
                    "window_text": window.text,
                    "field_registry_version": self.config.field_registry_version,
                },
                window_id=window.label,
            )
            if parsed is None:
                return [], error or "extract_failed"
            return list(parsed.get("facts") or []), None

        return invoke

    def _add_candidates(
        self,
        run: ChainRun,
        document: SourceDocument,
        window: DocumentWindow,
        candidates: list[dict[str, Any]],
    ) -> int:
        """Validate candidates into facts, recording one rejection per violation."""
        added = 0
        seen_ids = {fact.fact_id for fact in run.facts}

        def key(fact: SourceFact) -> tuple[str, str, str, str | None, str, int]:
            v2 = self.config.field_registry_version == "v2"
            return (
                fact.field_id,
                comparison_needle(fact.raw_value),
                fact.subject.status.value,
                fact.subject.subject_id,
                fact.polarity.value if v2 else "",
                fact.span_start if v2 and not fact.subject.subject_id else -1,
            )

        seen_values = {key(fact) for fact in run.facts}
        for candidate in candidates:
            try:
                fact = candidate_to_fact(
                    candidate,
                    document=document,
                    window=window,
                    allowed_field_ids=self.config.allowed_field_ids,
                    registry_version=self.config.field_registry_version,
                )
            except Exception as exc:  # noqa: BLE001 - every candidate rejection is recorded by reason
                run.rejections.append(
                    Rejection(
                        stage=StageName.EXTRACT,
                        window_id=window.label,
                        reason=getattr(exc, "reason", "candidate_invalid"),
                        detail=str(exc),
                    )
                )
                run.event(StageName.EXTRACT, "rejected", window_id=window.label, detail=str(exc))
                continue
            if fact.fact_id in seen_ids:
                run.event(
                    StageName.EXTRACT,
                    "merged_duplicate",
                    window_id=window.label,
                    fact_id=fact.fact_id,
                    detail="same source fact found in overlap",
                )
                continue
            identity = key(fact)
            if identity in seen_values:
                run.event(
                    StageName.EXTRACT,
                    "merged_duplicate",
                    window_id=window.label,
                    fact_id=fact.fact_id,
                    detail="same field, value and subject found in another window",
                )
                continue
            seen_ids.add(fact.fact_id)
            seen_values.add(identity)
            run.facts.append(fact)
            added += 1
            run.event(StageName.EXTRACT, "fact_added", window_id=window.label, fact_id=fact.fact_id)
        return added

    def _verify(self, document: SourceDocument, window: DocumentWindow, run: ChainRun) -> tuple[StageOutcome, str]:
        items = [fact for fact in run.facts if fact.window_id == window.label]
        if not items:
            return StageOutcome.EMPTY, "no facts to verify in this window"
        ids = [fact.fact_id for fact in items]
        parsed, error = self._call_json(
            run,
            stage=StageName.VERIFY,
            model_id=self.config.verify_model,
            prompt=VERIFY_PROMPT,
            prompt_version=VERIFY_PROMPT_VERSION,
            payload={
                "document_id": document.document_id,
                "window_id": window.label,
                "source_window_text": window.text,
                "items": [
                    {
                        "fact_id": fact.fact_id,
                        "field_id": fact.field_id,
                        "raw_value": fact.raw_value,
                        "polarity": fact.polarity.value,
                        "subject_status": fact.subject.status.value,
                        "subject_id": fact.subject.subject_id,
                        "quote": fact.quote,
                    }
                    for fact in items
                ],
            },
            window_id=window.label,
        )
        if parsed is None:
            for fact_id in ids:
                self._label(run, fact_id, VerificationLabel.UNVERIFIED, f"verify_call_failed: {error}")
            return StageOutcome.FAILURE, f"provider or schema failure after retries: {error}"

        result = reconcile(ids, parsed.get("verdicts", []), "fact_id")
        for fact_id in result.duplicates:
            run.event(StageName.VERIFY, "duplicate_ignored", window_id=window.label, fact_id=fact_id)
        for fact_id in result.unexpected:
            run.event(StageName.VERIFY, "unexpected_ignored", window_id=window.label, fact_id=fact_id)
        for fact_id in result.missing:
            run.event(StageName.VERIFY, "missing", window_id=window.label, fact_id=fact_id)
            self._label(run, fact_id, VerificationLabel.UNVERIFIED, "missing_verdict")
        for fact_id, item in result.matched.items():
            label = item.get("label")
            reason = str(item.get("reason", ""))
            if isinstance(label, str) and label in VERIFY_LABELS:
                self._label(run, fact_id, VerificationLabel(label), reason)
            else:
                self._label(run, fact_id, VerificationLabel.UNVERIFIED, "invalid_label")
        return StageOutcome.SUCCESS, f"{len(result.matched)} labelled, {len(result.missing)} missing"

    def _label(self, run: ChainRun, fact_id: str, label: VerificationLabel, reason: str) -> None:
        run.verifications.append(
            Verification(
                fact_id=fact_id,
                label=label,
                reason=reason,
                model_id=self.config.verify_model,
                prompt_version=VERIFY_PROMPT_VERSION,
            )
        )

    # -- provider boundary --------------------------------------------------

    def _call_json(
        self,
        run: ChainRun,
        *,
        stage: StageName,
        model_id: str,
        prompt: str,
        prompt_version: str,
        payload: dict[str, Any],
        window_id: str,
        presentation_version: str | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        payload_text = canonical_json(payload)
        last_error = "no attempt made"
        for attempt in range(1, self.config.max_attempts + 1):
            if self.config.max_provider_calls > 0 and run.provider_calls >= self.config.max_provider_calls:
                run.event(stage, "budget_exhausted", window_id=window_id)
                raise BudgetExhausted(
                    f"max_provider_calls={self.config.max_provider_calls} reached at {stage.value}",
                    run,
                )
            run.provider_calls += 1
            try:
                text = self.provider.invoke(stage=stage.value, model_id=model_id, prompt=prompt, payload=payload_text)
            except ProviderError as exc:
                last_error = f"provider: {exc}"
                run.event(stage, "attempt_failed", window_id=window_id, detail=last_error)
                continue
            try:
                parsed = json.loads(text)
                validate_reply_schema(parsed, stage.value)
            except (json.JSONDecodeError, ValueError, TypeError) as exc:
                last_error = f"parse: {exc}"
                run.event(stage, "attempt_failed", window_id=window_id, detail=last_error)
                continue
            logger.debug(
                "source fact chain stage ok: stage={}, window={}, attempt={}, presentation={}",
                stage.value,
                window_id,
                attempt,
                presentation_version,
            )
            return parsed, None
        run.event(stage, "failed", window_id=window_id, detail=last_error)
        return None, last_error


__all__ = ["BudgetExhausted", "ChainRunner"]
