"""Evaluation metrics for the deterministic fact chain.

Each metric states its own definition and reports numerator/denominator, so a
score can be audited instead of trusted. Matching rules:

* a predicted fact matches a gold fact when ``field_id`` is equal and either the
  compacted values or the spans overlap — deterministic and gold-set independent;
* ``laboratory`` and ``followup`` are scored as their own fields (never pooled
  into phenotype recall) because their gold sets are built separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.core.shared.tools.fact_chain.contracts import SourceFact
from src.core.shared.tools.fact_chain.core import comparison_needle
from src.core.tools.fact_chain.events.event_builder import ClinicalEvent
from src.core.tools.fact_chain.validation.conflict_detector import SourceConflict


@dataclass(frozen=True)
class GoldFact:
    """One human-labelled fact used as evaluation ground truth."""

    field_id: str
    raw_value: str
    quote: str
    polarity: str = "positive"
    subject_id: str | None = None
    span: tuple[int, int] = (0, 0)
    time_value: str | None = None
    ontology_id: str | None = None


@dataclass(frozen=True)
class MetricValue:
    """One metric with its supporting counts."""

    name: str
    value: float
    numerator: float
    denominator: float
    note: str = ""


@dataclass(frozen=True)
class EvaluationReport:
    """All metrics for one evaluation run."""

    metrics: tuple[MetricValue, ...] = field(default_factory=tuple)

    def value(self, name: str) -> float:
        for metric in self.metrics:
            if metric.name == name:
                return metric.value
        raise KeyError(name)


def _ratio(name: str, hits: int, total: int, *, note: str = "") -> MetricValue:
    value = 0.0 if total == 0 else hits / total
    return MetricValue(name=name, value=value, numerator=float(hits), denominator=float(total), note=note)


def _match(predicted: SourceFact, gold: GoldFact) -> bool:
    if predicted.field_id != gold.field_id:
        return False
    if comparison_needle(predicted.raw_value) == comparison_needle(gold.raw_value):
        return True
    return (
        bool(gold.span[1] > gold.span[0]) and predicted.span_start < gold.span[1] and gold.span[0] < predicted.span_end
    )


def _matched_pairs(predicted: list[SourceFact], gold: list[GoldFact]) -> list[tuple[SourceFact, GoldFact]]:
    pairs: list[tuple[SourceFact, GoldFact]] = []
    used: set[int] = set()
    for fact in predicted:
        for index, gold_fact in enumerate(gold):
            if index in used:
                continue
            if _match(fact, gold_fact):
                used.add(index)
                pairs.append((fact, gold_fact))
                break
    return pairs


def compute_metrics(
    predicted: list[SourceFact],
    gold: list[GoldFact],
    *,
    events: list[ClinicalEvent] | None = None,
    conflicts: list[SourceConflict] | None = None,
    expected_conflicts: int = 0,
    normalized_pairs: list[tuple[str | None, str | None]] | None = None,
    provider_calls: int = 0,
    documents: int = 1,
    latency_seconds: float = 0.0,
) -> EvaluationReport:
    """Compute the fact-chain metrics over one document or one batch.

    Args:
        predicted: Facts produced by the chain.
        gold: Human-labelled facts for the same documents.
        events: Built clinical events (for temporal accuracy).
        conflicts: Detected conflicts (for detection recall).
        expected_conflicts: Number of conflicts the gold set contains.
        normalized_pairs: ``(predicted_id, gold_id)`` ontology pairs, one per
            standardized mention.
        provider_calls: Model calls spent producing ``predicted``.
        documents: Documents in the batch.
        latency_seconds: End-to-end wall clock for the batch.

    Returns:
        A report with one ``MetricValue`` per metric.
    """
    pairs = _matched_pairs(predicted, gold)
    metrics: list[MetricValue] = [
        _ratio(
            "evidence_exact_match",
            sum(1 for fact, gold_fact in pairs if comparison_needle(fact.quote) == comparison_needle(gold_fact.quote)),
            len(gold),
            note="quote equals the gold quote after whitespace folding",
        ),
        _ratio(
            "mention_span_accuracy",
            sum(1 for fact, gold_fact in pairs if fact.value_span is not None and _span_overlaps(fact, gold_fact)),
            len(gold),
            note="raw value span overlaps the gold span",
        ),
        _ratio("field_accuracy", len(pairs), len(gold), note="field id equals the gold field id"),
        _ratio(
            "subject_linking_accuracy",
            sum(1 for fact, gold_fact in pairs if (fact.subject.subject_id or None) == gold_fact.subject_id),
            len(gold),
        ),
        _ratio(
            "negation_accuracy",
            sum(1 for fact, gold_fact in pairs if fact.polarity.value == gold_fact.polarity),
            len(gold),
        ),
        _ratio(
            "temporal_accuracy",
            sum(1 for fact, gold_fact in pairs if _time_matches(fact, gold_fact, events or [])),
            len(gold),
        ),
        _ratio(
            "normalization_accuracy",
            sum(1 for predicted_id, gold_id in (normalized_pairs or []) if predicted_id == gold_id),
            len(normalized_pairs or []),
        ),
        _ratio(
            "conflict_detection_recall",
            min(len(conflicts or []), expected_conflicts),
            expected_conflicts,
            note="detected conflicts capped by the gold conflict count",
        ),
        MetricValue(
            name="llm_calls_per_document",
            value=provider_calls / documents if documents else 0.0,
            numerator=float(provider_calls),
            denominator=float(documents),
        ),
        MetricValue(
            name="processing_latency_seconds",
            value=latency_seconds,
            numerator=latency_seconds,
            denominator=float(documents),
        ),
    ]
    return EvaluationReport(metrics=tuple(metrics))


def _span_overlaps(fact: SourceFact, gold_fact: GoldFact) -> bool:
    if gold_fact.span[1] <= gold_fact.span[0] or fact.value_span is None:
        return False
    start, end = fact.value_span
    return start < gold_fact.span[1] and gold_fact.span[0] < end


def _time_matches(fact: SourceFact, gold_fact: GoldFact, events: list[ClinicalEvent]) -> bool:
    if gold_fact.time_value is None:
        return True
    for event in events:
        if fact.fact_id not in event.fact_ids or event.time is None:
            continue
        return event.time.value.startswith(gold_fact.time_value)
    return False


__all__ = ["EvaluationReport", "GoldFact", "MetricValue", "compute_metrics"]
