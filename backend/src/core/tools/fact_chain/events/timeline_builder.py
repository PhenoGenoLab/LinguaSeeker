"""Timeline assembly: order clinical events and state their relations.

The builder is deliberately conservative. It states a ``BEFORE`` relation only
from comparable time values (calendar dates, then year-month, then durations)
and an ``AFTER`` relation only when a relative expression is anchored to the
event that precedes it in document order. No time, no relation — a guessed
timeline is worse than an unordered one.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re

from src.core.tools.fact_chain.events.event_builder import ClinicalEvent, ClinicalEventType


class TemporalRelation(str, Enum):
    """Directed relation between two clinical events."""

    BEFORE = "BEFORE"
    AFTER = "AFTER"
    DURING = "DURING"
    CAUSED = "CAUSED"
    WORSENED_AFTER = "WORSENED_AFTER"
    IMPROVED_AFTER = "IMPROVED_AFTER"


@dataclass(frozen=True)
class EventRelation:
    """One directed relation between two events of the same patient."""

    source_event_id: str
    target_event_id: str
    relation: TemporalRelation


@dataclass(frozen=True)
class Timeline:
    """Anchored events plus their relations."""

    events: tuple[ClinicalEvent, ...] = ()
    relations: tuple[EventRelation, ...] = ()


_CALENDAR_PATTERN = re.compile(r"^(?P<year>\d{4})(?:-(?P<month>\d{2})(?:-(?P<day>\d{2}))?)?$")


def _calendar_key(value: str) -> tuple[int, int, int] | None:
    match = _CALENDAR_PATTERN.match(value)
    if match is None:
        return None
    return (
        int(match.group("year")),
        int(match.group("month") or 1),
        int(match.group("day") or 1),
    )


class TimelineBuilder:
    """Order events and derive relations between them."""

    def build(self, events: list[ClinicalEvent]) -> Timeline:
        """Return anchored events and their relations.

        Relative expressions are anchored to the latest calendar-dated event that
        precedes them in document order; the returned events carry that anchor so
        persistence keeps the resolved reference.
        """
        anchored: list[ClinicalEvent] = []
        relations: list[EventRelation] = []
        last_dated: ClinicalEvent | None = None
        for event in events:
            time = event.time
            if time is None:
                anchored.append(event)
                continue
            if time.type == "relative" and time.anchor_event_id is None and last_dated is not None:
                event = ClinicalEvent(
                    event_id=event.event_id,
                    event_type=event.event_type,
                    subject_id=event.subject_id,
                    fact_ids=event.fact_ids,
                    time=type(time)(type=time.type, value=time.value, anchor_event_id=last_dated.event_id),
                    description=event.description,
                )
                relations.append(EventRelation(event.event_id, last_dated.event_id, TemporalRelation.AFTER))
            if time.type in {"absolute", "duration"}:
                last_dated = event
            anchored.append(event)

        dated = [
            (index, event) for index, event in enumerate(anchored) if event.time and _calendar_key(event.time.value)
        ]
        dated.sort(key=lambda item: (_calendar_key(item[1].time.value) or (0, 0, 0), item[0]))
        for (_, earlier), (_, later) in zip(dated, dated[1:]):
            if earlier.event_id == later.event_id:
                continue
            relations.append(EventRelation(earlier.event_id, later.event_id, TemporalRelation.BEFORE))

        for event in anchored:
            follow = self._follow_relation(event, anchored)
            if follow is not None:
                relations.append(follow)

        return Timeline(events=tuple(anchored), relations=_dedupe(relations))

    def _follow_relation(self, event: ClinicalEvent, events: list[ClinicalEvent]) -> EventRelation | None:
        """Relate a worsening/improvement node to the latest earlier dated event."""
        if event.event_type not in {ClinicalEventType.CLINICAL_WORSENING, ClinicalEventType.CLINICAL_IMPROVEMENT}:
            return None
        earlier = [
            candidate
            for candidate in events
            if candidate.time is not None
            and _calendar_key(candidate.time.value)
            and event.time is not None
            and _calendar_key(event.time.value)
            and (_calendar_key(candidate.time.value) or (0, 0, 0)) < (_calendar_key(event.time.value) or (0, 0, 0))
        ]
        if not earlier:
            return None
        target = max(earlier, key=lambda candidate: _calendar_key(candidate.time.value) or (0, 0, 0))
        relation = (
            TemporalRelation.WORSENED_AFTER
            if event.event_type is ClinicalEventType.CLINICAL_WORSENING
            else TemporalRelation.IMPROVED_AFTER
        )
        return EventRelation(event.event_id, target.event_id, relation)


def _dedupe(relations: list[EventRelation]) -> tuple[EventRelation, ...]:
    seen: set[tuple[str, str, TemporalRelation]] = set()
    unique: list[EventRelation] = []
    for relation in relations:
        key = (relation.source_event_id, relation.target_event_id, relation.relation)
        if key in seen:
            continue
        seen.add(key)
        unique.append(relation)
    return tuple(unique)


__all__ = ["EventRelation", "TemporalRelation", "Timeline", "TimelineBuilder"]
