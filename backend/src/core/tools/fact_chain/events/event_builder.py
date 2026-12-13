"""Clinical event construction from source facts.

A ``ClinicalEvent`` is the unit a timeline and a clinician actually reason about:
"this patient's DLCO was 53% in March 2021", not "one fact row". Events never
invent content — they group facts that share an event type and a time
expression, and keep the fact ids so the evidence chain stays traceable.

Time comes from the fact's own quote, so an event's position is evidence-based;
a fact without a recognisable time produces an untimed event rather than a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib

from src.core.shared.tools.fact_chain.contracts import SourceFact
from src.core.tools.fact_chain.contracts import TimeExpression
from src.core.tools.fact_chain.rules.temporal import extract_time_expressions


class ClinicalEventType(str, Enum):
    """Clinical actions and states that form a patient timeline."""

    ADMISSION = "ADMISSION"
    DIAGNOSTIC_TEST = "DIAGNOSTIC_TEST"
    DIAGNOSIS = "DIAGNOSIS"
    TREATMENT_STARTED = "TREATMENT_STARTED"
    TREATMENT_STOPPED = "TREATMENT_STOPPED"
    DISCHARGE = "DISCHARGE"
    READMISSION = "READMISSION"
    CLINICAL_WORSENING = "CLINICAL_WORSENING"
    CLINICAL_IMPROVEMENT = "CLINICAL_IMPROVEMENT"
    FOLLOWUP = "FOLLOWUP"
    TRANSPLANT_REFERRAL = "TRANSPLANT_REFERRAL"


@dataclass(frozen=True)
class ClinicalEvent:
    """One node of a patient timeline, backed by source facts."""

    event_id: str
    event_type: ClinicalEventType
    subject_id: str
    fact_ids: tuple[str, ...]
    time: TimeExpression | None
    description: str = ""


# Field -> event type. Fields that only qualify another field (gene, variant,
# zygosity) are not events on their own and stay out of the timeline.
FIELD_EVENT_TYPES: dict[str, ClinicalEventType] = {
    # v1 and v2 name the same fact; both must land on the admission node.
    "B.age_at_presentation": ClinicalEventType.ADMISSION,
    "B.age_of_onset": ClinicalEventType.ADMISSION,
    "B.laboratory_results": ClinicalEventType.DIAGNOSTIC_TEST,
    "B.functional_test_results": ClinicalEventType.DIAGNOSTIC_TEST,
    "B.hemodynamic_findings": ClinicalEventType.DIAGNOSTIC_TEST,
    "B.imaging_findings": ClinicalEventType.DIAGNOSTIC_TEST,
    "B.diagnosis": ClinicalEventType.DIAGNOSIS,
    "B.treatment": ClinicalEventType.TREATMENT_STARTED,
    "B.treatment_response": ClinicalEventType.CLINICAL_IMPROVEMENT,
    "B.followup": ClinicalEventType.FOLLOWUP,
    "B.outcome": ClinicalEventType.FOLLOWUP,
    "B.symptom_duration": ClinicalEventType.FOLLOWUP,
}

# Words that turn a follow-up fact into a deterioration or improvement node.
WORSENING_MARKERS: tuple[str, ...] = ("piora", "agravamento", "deterior", "worsening", "declin", "redução", "reducao")
IMPROVEMENT_MARKERS: tuple[str, ...] = ("melhora", "melhoria", "improve", "resol", "recupera", "aumento")

DEFAULT_SUBJECT_ID = "patient-1"
UNTIMED_KEY = "untimed"


def event_id_for(
    document_id: str,
    event_type: ClinicalEventType,
    time_value: str | None,
    *,
    subject_id: str = DEFAULT_SUBJECT_ID,
) -> str:
    """Stable event id from document, subject, type and time."""
    identity = f"{document_id}:{subject_id}:{event_type.value}:{time_value or UNTIMED_KEY}"
    return "E-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def _direction(raw_value: str, quote: str) -> ClinicalEventType | None:
    """Direction of a follow-up fact, when the text states one."""
    haystack = f"{raw_value} {quote}".lower()
    if any(marker in haystack for marker in WORSENING_MARKERS):
        return ClinicalEventType.CLINICAL_WORSENING
    if any(marker in haystack for marker in IMPROVEMENT_MARKERS):
        return ClinicalEventType.CLINICAL_IMPROVEMENT
    return None


def _event_type(fact: SourceFact) -> ClinicalEventType | None:
    if fact.field_id in FIELD_EVENT_TYPES:
        base = FIELD_EVENT_TYPES[fact.field_id]
        if fact.field_id in {"B.followup", "B.outcome", "B.treatment_response"}:
            return _direction(fact.raw_value, fact.quote) or base
        return base
    return None


@dataclass
class EventBuilder:
    """Group source facts into clinical events.

    The builder is deterministic: the same facts always produce the same event
    ids, so a re-run appends nothing new to the event table.
    """

    default_subject_id: str = DEFAULT_SUBJECT_ID

    def build(self, facts: tuple[SourceFact, ...] | list[SourceFact]) -> list[ClinicalEvent]:
        """Return one event per (type, time) group, in document order."""
        grouped: dict[tuple[str, ClinicalEventType, str, str | None], list[SourceFact]] = {}
        order: list[tuple[str, ClinicalEventType, str, str | None]] = []
        for fact in facts:
            event_type = _event_type(fact)
            if event_type is None:
                continue
            time = self._time_for(fact)
            subject_id = fact.subject.subject_id or self.default_subject_id
            # Subject belongs in the key: one patient's DLCO must never merge with
            # a cohort's or a cited case's measurement taken the same month.
            key = (fact.document_id, event_type, subject_id, time.value if time else None)
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            grouped[key].append(fact)

        events: list[ClinicalEvent] = []
        for key in order:
            document_id, event_type, subject_id, time_value = key
            members = grouped[key]
            events.append(
                ClinicalEvent(
                    event_id=event_id_for(document_id, event_type, time_value, subject_id=subject_id),
                    event_type=event_type,
                    subject_id=subject_id,
                    fact_ids=tuple(fact.fact_id for fact in members),
                    time=self._time_for(members[0]),
                    description=self._describe(event_type, members),
                )
            )
        return events

    def _time_for(self, fact: SourceFact) -> TimeExpression | None:
        matches = extract_time_expressions(fact.quote)
        return matches[0].expression if matches else None

    def _describe(self, event_type: ClinicalEventType, members: list[SourceFact]) -> str:
        values = ", ".join(fact.raw_value for fact in members)
        return f"{event_type.value}: {values}" if values else event_type.value


__all__ = [
    "ClinicalEvent",
    "ClinicalEventType",
    "EventBuilder",
    "FIELD_EVENT_TYPES",
    "IMPROVEMENT_MARKERS",
    "WORSENING_MARKERS",
    "event_id_for",
]
