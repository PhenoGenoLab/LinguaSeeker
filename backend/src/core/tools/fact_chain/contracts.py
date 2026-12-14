"""Typed contracts for the deterministic fact-extraction engine.

The engine turns text into ``FactCandidate`` records that the existing chain
contract (``candidate_to_fact``) can validate unchanged: a candidate carries the
verbatim value, the sentence-level quote and the subject/polarity assignment a
rule decided. Rules always speak the *v2* field vocabulary; the extractor
resolves each candidate against the registry the run actually allows, so a v1
chain keeps exactly the six original fields.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from src.core.shared.tools.fact_chain.contracts import (
    ALLOWED_FIELD_IDS,
    FIELD_REGISTRIES,
    POLARITIES,
    SubjectScope,
    SubjectStatus,
)

# v2 field -> v1 field for facts that already existed under a v1 name.
FIELD_ALIASES_V2_TO_V1: dict[str, str] = {
    "B.age_at_presentation": "B.age_of_onset",
    "B.clinical_symptoms": "B.clinical_phenotypes",
    "B.clinical_signs": "B.clinical_phenotypes",
}

# Fields the rule engine can produce without a language model.
RULE_COVERED_FIELDS: frozenset[str] = frozenset(
    {
        "A.gene_symbol",
        "A.variant_hgvs_c",
        "A.variant_hgvs_p",
        "A.zygosity",
        "A.variant_consequence",
        "A.acmg_classification",
        "A.acmg_criteria",
        "B.age_at_presentation",
        "B.symptom_duration",
        "B.laboratory_results",
        "B.functional_test_results",
        "B.hemodynamic_findings",
        "B.diagnosis",
        "B.treatment",
    }
)


def resolve_field_id(field_id: str, allowed_field_ids: tuple[str, ...] = ALLOWED_FIELD_IDS) -> str | None:
    """Map a rule's v2 field id onto the registry the run allows.

    Returns ``None`` when the field is not part of the active registry, which is
    how v1 runs stay limited to the original six fields.
    """
    if field_id in allowed_field_ids:
        return field_id
    alias = FIELD_ALIASES_V2_TO_V1.get(field_id)
    if alias is not None and alias in allowed_field_ids:
        return alias
    return None


def allowed_fields_for(registry_version: str) -> tuple[str, ...]:
    """Every field id a registry version accepts."""
    return tuple(FIELD_REGISTRIES[registry_version])


def rule_covered_fields(allowed_field_ids: tuple[str, ...] = ALLOWED_FIELD_IDS) -> frozenset[str]:
    """Subset of the active registry that rules can produce on their own."""
    covered: set[str] = set()
    for rule_field in RULE_COVERED_FIELDS:
        if rule_field in allowed_field_ids:
            covered.add(rule_field)
        resolved = resolve_field_id(rule_field, allowed_field_ids)
        if resolved is not None:
            covered.add(resolved)
    return frozenset(covered)


@dataclass(frozen=True)
class TimeExpression:
    """Normalised time of a clinical event.

    ``absolute`` carries a calendar value (``2021-03``), ``duration`` an ISO 8601
    elapsed time (``P5M``) and ``relative`` a duration whose position depends on
    ``anchor_event_id``.
    """

    type: Literal["absolute", "relative", "duration"]
    value: str
    anchor_event_id: str | None = None


@dataclass(frozen=True)
class FactCandidate:
    """One deterministic extraction candidate, before contract validation."""

    field_id: str
    raw_value: str
    polarity: str
    subject_scope: str
    subject_id: str | None
    quote: str
    extractor: str
    window_id: int = 0
    rule_id: str | None = None
    certainty: str = "asserted"
    # Window-local offsets of ``raw_value`` inside the window text.
    span: tuple[int, int] | None = None

    @property
    def subject_status(self) -> str:
        """Contract form of the subject: an id is required for ``known``."""
        if self.subject_scope == SubjectScope.UNKNOWN.value or not self.subject_id:
            return SubjectStatus.UNKNOWN.value
        return SubjectStatus.KNOWN.value

    def to_candidate_dict(self) -> dict[str, object]:
        """Render the dict shape ``candidate_to_fact`` validates."""
        return {
            "field_id": self.field_id,
            "raw_value": self.raw_value,
            "polarity": self.polarity,
            "subject_status": self.subject_status,
            "subject_id": self.subject_id if self.subject_status == SubjectStatus.KNOWN.value else None,
            "subject_scope": self.subject_scope,
            "quote": self.quote,
        }

    def __post_init__(self) -> None:
        if self.polarity not in POLARITIES:
            raise ValueError(f"invalid polarity: {self.polarity}")
        SubjectScope(self.subject_scope)


@dataclass(frozen=True)
class RuleResult:
    """All rule candidates for a document plus the windows the model may skip."""

    candidates: tuple[FactCandidate, ...] = ()
    skipped_windows: tuple[int, ...] = ()
    pending_windows: tuple[int, ...] = ()
    # Extraction counters per rule id, for audit and metrics.
    matches_by_rule: dict[str, int] = field(default_factory=dict)

    def candidates_for(self, window_id: int) -> tuple[FactCandidate, ...]:
        """Candidates produced inside one window."""
        return tuple(candidate for candidate in self.candidates if candidate.window_id == window_id)


__all__ = [
    "FIELD_ALIASES_V2_TO_V1",
    "RULE_COVERED_FIELDS",
    "FactCandidate",
    "RuleResult",
    "TimeExpression",
    "allowed_fields_for",
    "resolve_field_id",
    "rule_covered_fields",
]
