"""Ports for read-only access to fact-chain derived data (timeline, conflicts).

The Review side of the product reads these views through ``/api/v1``; the store
implementation owns the database. Nothing in this module knows which driver is
used or how a transaction is scoped.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.core.tools.fact_chain.events.timeline_builder import Timeline
    from src.core.tools.fact_chain.validation.conflict_detector import SourceConflict


@dataclass(frozen=True)
class TimelineEventView:
    """One clinical event of a document timeline."""

    event_id: str
    event_type: str
    subject_id: str | None
    fact_ids: tuple[str, ...]
    time_type: str | None = None
    time_value: str | None = None
    anchor_event_id: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class TimelineRelationView:
    """One directed relation between two timeline events."""

    source_event_id: str
    target_event_id: str
    relation_type: str


@dataclass(frozen=True)
class TimelineView:
    """A document's events plus their relations."""

    document_id: str
    events: tuple[TimelineEventView, ...] = field(default_factory=tuple)
    relations: tuple[TimelineRelationView, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ConflictClaimView:
    """One side of a stored disagreement."""

    fact_id: str
    field_id: str
    raw_value: str
    quote: str
    span: tuple[int, int]
    polarity: str
    scope: str


@dataclass(frozen=True)
class ConflictView:
    """One stored intra-document conflict."""

    conflict_id: str
    document_id: str
    conflict_type: str
    status: str
    claims: tuple[ConflictClaimView, ...] = field(default_factory=tuple)
    resolved_by: str | None = None
    resolved_at: datetime | None = None


class FactChainReadStore(Protocol):
    """Read a document's timeline and conflicts."""

    async def get_timeline(self, document_id: str) -> TimelineView: ...

    async def get_conflicts(self, document_id: str, *, status: str | None = None) -> tuple[ConflictView, ...]: ...


class FactChainWriter(Protocol):
    """Persist one document's derived timeline and conflicts.

    The Phase 3 adapter owns no session; the writer owns the transaction so the
    pipeline stays free of persistence plumbing. ``pipeline_version`` is captured
    when the writer is built, not per call.
    """

    async def save_timeline(
        self,
        *,
        document_id: str,
        timeline: "Timeline",
        conflicts: Sequence["SourceConflict"],
    ) -> None: ...


__all__ = [
    "ConflictClaimView",
    "ConflictView",
    "FactChainReadStore",
    "FactChainWriter",
    "TimelineEventView",
    "TimelineRelationView",
    "TimelineView",
]
