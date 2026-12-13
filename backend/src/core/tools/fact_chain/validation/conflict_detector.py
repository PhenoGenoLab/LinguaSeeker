"""Literature-internal conflict detection.

A single paper can disagree with itself: the discussion says lung transplant while
the case section says liver transplant, a table reports a different value than the
prose, a finding is asserted in one place and negated in another, or the dates run
backwards. None of that should silently become evidence, so every detected
disagreement is a ``SourceConflict`` with the claims attached and status
``unresolved`` until a reviewer rules on it.

Detectors only fire on evidence they can name:

* ``SAME_FIELD_DIFFERENT_VALUE`` — same field and subject, different value, and
  no temporal separation between the facts (two DLCO measurements in March and
  September are observations, not a contradiction).
* ``SECTION_CONTRADICTION`` — same as above but the facts come from different
  subject scopes (background prose vs the reported case).
* ``TABLE_TEXT_MISMATCH`` — same as above but one claim is written in table
  markup (a MinerU table row or literal ``|`` cells) and the other in prose.
* ``CERTAINTY_CONFLICT`` — the same field and value asserted and negated.
* ``TEMPORAL_ORDER_CONFLICT`` — a later event in the document carries an earlier
  calendar value.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib

from src.core.shared.tools.fact_chain.contracts import SourceFact, SubjectScope
from src.core.shared.tools.fact_chain.core import comparison_needle
from src.core.tools.fact_chain.events.event_builder import ClinicalEvent
from src.core.tools.fact_chain.rules.temporal import extract_time_expressions


class ConflictType(str, Enum):
    """Kind of disagreement found inside one document."""

    SAME_FIELD_DIFFERENT_VALUE = "same_field_different_value"
    SECTION_CONTRADICTION = "section_contradiction"
    TABLE_TEXT_MISMATCH = "table_text_mismatch"
    TEMPORAL_ORDER_CONFLICT = "temporal_order_conflict"
    CERTAINTY_CONFLICT = "certainty_conflict"


@dataclass(frozen=True)
class ConflictClaim:
    """One side of a disagreement, with the evidence that supports it."""

    fact_id: str
    field_id: str
    raw_value: str
    quote: str
    span: tuple[int, int]
    polarity: str
    scope: str


@dataclass(frozen=True)
class SourceConflict:
    """One unresolved disagreement between claims of the same document."""

    conflict_id: str
    document_id: str
    conflict_type: ConflictType
    claims: tuple[ConflictClaim, ...]
    status: str = "unresolved"
    detail: str = ""


def _claim(fact: SourceFact) -> ConflictClaim:
    return ConflictClaim(
        fact_id=fact.fact_id,
        field_id=fact.field_id,
        raw_value=fact.raw_value,
        quote=fact.quote,
        span=(fact.span_start, fact.span_end),
        polarity=fact.polarity.value,
        scope=fact.subject.scope.value,
    )


def conflict_id_for(document_id: str, conflict_type: ConflictType, fact_ids: tuple[str, ...]) -> str:
    """Stable id over the document, the conflict type and the participating facts."""
    digest = hashlib.sha256(f"{document_id}:{conflict_type.value}:{','.join(sorted(fact_ids))}".encode("utf-8"))
    return "C-" + digest.hexdigest()[:16]


def _subject_key(fact: SourceFact) -> tuple[str, str]:
    return fact.subject.status.value, fact.subject.subject_id or ""


def _is_table_quote(quote: str) -> bool:
    stripped = quote.lstrip()
    return stripped.startswith("|") or stripped.startswith("<table") or "|" in quote


@dataclass
class ConflictDetector:
    """Detect intra-document contradictions between facts and events."""

    def detect(
        self,
        facts: tuple[SourceFact, ...] | list[SourceFact],
        events: tuple[ClinicalEvent, ...] | list[ClinicalEvent] = (),
    ) -> list[SourceConflict]:
        """Return every conflict, one per disputed fact group."""
        conflicts: list[SourceConflict] = []
        conflicts.extend(self._value_conflicts(facts))
        conflicts.extend(self._certainty_conflicts(facts))
        conflicts.extend(self._temporal_conflicts(facts, events))
        return conflicts

    # -- value disagreements -------------------------------------------------

    def _value_conflicts(self, facts) -> list[SourceConflict]:
        grouped: dict[tuple[str, tuple[str, str]], list[SourceFact]] = {}
        for fact in facts:
            grouped.setdefault((fact.field_id, _subject_key(fact)), []).append(fact)
        conflicts: list[SourceConflict] = []
        for (field_id, _subject), members in grouped.items():
            if len({comparison_needle(fact.raw_value) for fact in members}) < 2:
                continue
            for left, right in _distinct_pairs(members):
                if comparison_needle(left.raw_value) == comparison_needle(right.raw_value):
                    continue
                if _temporally_separated(left, right):
                    continue
                conflict_type = self._classify_value_conflict(left, right)
                claims = (_claim(left), _claim(right))
                conflicts.append(
                    SourceConflict(
                        conflict_id=conflict_id_for(left.document_id, conflict_type, (left.fact_id, right.fact_id)),
                        document_id=left.document_id,
                        conflict_type=conflict_type,
                        claims=claims,
                        detail=f"{field_id}: {left.raw_value!r} vs {right.raw_value!r}",
                    )
                )
        return conflicts

    def _classify_value_conflict(self, left: SourceFact, right: SourceFact) -> ConflictType:
        # Table-vs-prose is the narrowest, most actionable diagnosis; a scope
        # difference explains the disagreement without implying an error.
        if _is_table_quote(left.quote) != _is_table_quote(right.quote):
            return ConflictType.TABLE_TEXT_MISMATCH
        if left.subject.scope is not right.subject.scope and SubjectScope.UNKNOWN not in {
            left.subject.scope,
            right.subject.scope,
        }:
            return ConflictType.SECTION_CONTRADICTION
        return ConflictType.SAME_FIELD_DIFFERENT_VALUE

    # -- certainty disagreements ---------------------------------------------

    def _certainty_conflicts(self, facts) -> list[SourceConflict]:
        grouped: dict[tuple[str, str, tuple[str, str]], list[SourceFact]] = {}
        for fact in facts:
            key = (fact.field_id, comparison_needle(fact.raw_value), _subject_key(fact))
            grouped.setdefault(key, []).append(fact)
        conflicts: list[SourceConflict] = []
        for members in grouped.values():
            polarities = {fact.polarity.value for fact in members}
            if "positive" not in polarities or not polarities & {"negative", "uncertain"}:
                continue
            positive = next(fact for fact in members if fact.polarity.value == "positive")
            other = next(fact for fact in members if fact.polarity.value != "positive")
            conflicts.append(
                SourceConflict(
                    conflict_id=conflict_id_for(
                        positive.document_id,
                        ConflictType.CERTAINTY_CONFLICT,
                        (positive.fact_id, other.fact_id),
                    ),
                    document_id=positive.document_id,
                    conflict_type=ConflictType.CERTAINTY_CONFLICT,
                    claims=(_claim(positive), _claim(other)),
                    detail=f"{positive.field_id}: {positive.raw_value!r} asserted and {other.polarity.value}",
                )
            )
        return conflicts

    # -- temporal disagreements ----------------------------------------------

    def _temporal_conflicts(self, facts, events) -> list[SourceConflict]:
        calendar_events = [
            event
            for event in events
            if event.time is not None and event.time.type == "absolute" and _calendar_key(event.time.value)
        ]
        if len(calendar_events) < 2:
            return []
        fact_by_id = {fact.fact_id: fact for fact in facts}
        ordered = sorted(calendar_events, key=lambda event: _document_position(event, fact_by_id))
        conflicts: list[SourceConflict] = []
        for earlier_in_document, later_in_document in zip(ordered, ordered[1:]):
            if _document_position(earlier_in_document, fact_by_id) == _document_position(later_in_document, fact_by_id):
                continue
            first_date = _calendar_key(earlier_in_document.time.value)
            second_date = _calendar_key(later_in_document.time.value)
            if first_date is None or second_date is None or first_date <= second_date:
                continue
            claims = tuple(
                _claim(fact_by_id[fact_id])
                for event in (earlier_in_document, later_in_document)
                for fact_id in event.fact_ids
                if fact_id in fact_by_id
            )
            if len(claims) < 2:
                continue
            fact_ids = tuple(claim.fact_id for claim in claims)
            document_id = fact_by_id[claims[0].fact_id].document_id
            conflicts.append(
                SourceConflict(
                    conflict_id=conflict_id_for(document_id, ConflictType.TEMPORAL_ORDER_CONFLICT, fact_ids),
                    document_id=document_id,
                    conflict_type=ConflictType.TEMPORAL_ORDER_CONFLICT,
                    claims=claims,
                    detail=f"document order {earlier_in_document.time.value} then {later_in_document.time.value}",
                )
            )
        return conflicts


def _distinct_pairs(facts: list[SourceFact]) -> list[tuple[SourceFact, SourceFact]]:
    pairs: list[tuple[SourceFact, SourceFact]] = []
    for index, left in enumerate(facts):
        for right in facts[index + 1 :]:
            pairs.append((left, right))
    return pairs


def _temporally_separated(left: SourceFact, right: SourceFact) -> bool:
    """True when the two facts state observations at different times."""
    left_times = {match.expression.value for match in extract_time_expressions(left.quote)}
    right_times = {match.expression.value for match in extract_time_expressions(right.quote)}
    return bool(left_times and right_times and left_times != right_times)


def _calendar_key(value: str) -> tuple[int, int, int] | None:
    parts = value.split("-")
    try:
        year = int(parts[0])
        month = int(parts[1]) if len(parts) > 1 else 1
        day = int(parts[2]) if len(parts) > 2 else 1
    except (IndexError, ValueError):
        return None
    return year, month, day


def _document_position(event: ClinicalEvent, fact_by_id: dict[str, SourceFact]) -> int:
    positions = [fact_by_id[fact_id].span_start for fact_id in event.fact_ids if fact_id in fact_by_id]
    return min(positions) if positions else 0


__all__ = [
    "ConflictClaim",
    "ConflictDetector",
    "ConflictType",
    "SourceConflict",
    "conflict_id_for",
]
