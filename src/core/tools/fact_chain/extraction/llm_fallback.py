"""LLM fallback: keep model calls for the windows rules cannot cover.

The runner owns provider calls, retries and the call budget, so this module keeps
the decisions that belong to the fallback itself: which windows still need a
model, which candidate shapes are even worth validating, and how rule and model
candidates are merged without duplicating a fact.

Merging is rule-first on purpose. When a rule and the model both report the same
field and value for the same subject, the rule's evidence wins because its span
is deterministic; the model copy is dropped and counted, never silently kept.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from src.core.shared.tools.fact_chain.contracts import DocumentWindow
from src.core.shared.tools.fact_chain.core import comparison_needle
from src.core.tools.fact_chain.contracts import FactCandidate, RuleResult
from src.core.tools.fact_chain.validation.schema_validator import validate_candidate_shape

# ``invoke`` returns the raw candidate dicts of one window, or an error string.
WindowInvoke = Callable[[DocumentWindow], tuple[list[dict[str, object]], str | None]]


@dataclass(frozen=True)
class RejectedCandidate:
    """A model candidate refused before contract conversion."""

    window_id: int
    candidate: dict[str, object]
    problems: tuple[str, ...]


@dataclass(frozen=True)
class FallbackResult:
    """Model candidates grouped by window, plus everything refused or failed."""

    candidates_by_window: dict[int, tuple[dict[str, object], ...]] = field(default_factory=dict)
    errors_by_window: dict[int, str] = field(default_factory=dict)
    rejected: tuple[RejectedCandidate, ...] = ()
    calls: int = 0

    @property
    def candidates(self) -> tuple[dict[str, object], ...]:
        return tuple(
            candidate for window in sorted(self.candidates_by_window) for candidate in self.candidates_by_window[window]
        )


def pending_windows(rule_result: RuleResult, windows: list[DocumentWindow]) -> list[DocumentWindow]:
    """Windows the model still has to read, in reading order."""
    pending = set(rule_result.pending_windows)
    return [window for window in windows if window.window_id in pending]


def merge_candidates(
    rule_candidates: list[FactCandidate],
    llm_candidates: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Render every candidate as a contract dict, dropping model duplicates.

    Args:
        rule_candidates: Deterministic candidates, in extraction order.
        llm_candidates: Raw model candidates for the same document.

    Returns:
        Contract dicts with rule candidates first. A model candidate whose
        ``(field_id, value)`` already exists among the rule candidates is dropped
        because the deterministic evidence (span and subject) is authoritative.
    """
    merged: list[dict[str, object]] = [candidate.to_candidate_dict() for candidate in rule_candidates]
    seen = {_identity(str(candidate["field_id"]), str(candidate["raw_value"])) for candidate in merged}
    for candidate in llm_candidates:
        identity = _identity(str(candidate.get("field_id", "")), str(candidate.get("raw_value", "")))
        if identity in seen:
            continue
        seen.add(identity)
        merged.append(candidate)
    return merged


def _identity(field_id: str, raw_value: str) -> tuple[str, str]:
    """Field + value identity: one statement, whichever source found it."""
    return field_id, comparison_needle(raw_value)


class LLMFallbackExtractor:
    """Select residual windows, screen their candidates and merge the survivors."""

    def extract_window(self, window: DocumentWindow, invoke: WindowInvoke) -> FallbackResult:
        """Read one window with ``invoke`` and screen its candidates."""
        candidates, error = invoke(window)
        if error is not None:
            return FallbackResult(errors_by_window={window.window_id: error}, calls=1)
        accepted: list[dict[str, object]] = []
        rejected: list[RejectedCandidate] = []
        for candidate in candidates:
            problems = validate_candidate_shape(candidate)
            if problems:
                rejected.append(RejectedCandidate(window.window_id, candidate, problems))
                continue
            accepted.append(candidate)
        return FallbackResult(
            candidates_by_window={window.window_id: tuple(accepted)},
            rejected=tuple(rejected),
            calls=1,
        )

    def extract(self, rule_result: RuleResult, windows: list[DocumentWindow], invoke: WindowInvoke) -> FallbackResult:
        """Run ``invoke`` for every pending window and collect its candidates.

        Args:
            rule_result: Rule output for the document.
            windows: Planned windows in reading order.
            invoke: Callable ``(window) -> (candidates, error)`` supplied by the
                runner so retries, budget accounting and audit events stay in one
                place.

        Returns:
            Model candidates per window, the refused candidates and the per-window
            error text, if any.
        """
        candidates_by_window: dict[int, tuple[dict[str, object], ...]] = {}
        errors: dict[int, str] = {}
        rejected: list[RejectedCandidate] = []
        calls = 0
        for window in pending_windows(rule_result, windows):
            result = self.extract_window(window, invoke)
            calls += result.calls
            candidates_by_window.update(result.candidates_by_window)
            errors.update(result.errors_by_window)
            rejected.extend(result.rejected)
        return FallbackResult(
            candidates_by_window=candidates_by_window,
            errors_by_window=errors,
            rejected=tuple(rejected),
            calls=calls,
        )


__all__ = [
    "FallbackResult",
    "LLMFallbackExtractor",
    "RejectedCandidate",
    "WindowInvoke",
    "merge_candidates",
    "pending_windows",
]
