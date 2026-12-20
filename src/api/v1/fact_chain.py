"""Read-only fact-chain routes: timeline and conflicts for the Review service.

These endpoints expose the Phase 3 derived data that Review needs without
widening the Review service boundary: events, their relations and the
unresolved conflicts of one document. Only reads are exposed — conflicts are
resolved by reviewers through the Review workflow, not by mutating extraction
output here.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from src.api.auth import require_api_key
from src.api.deps import get_fact_chain_read_store
from src.ports.fact_chain import (
    ConflictClaimView,
    ConflictView,
    FactChainReadStore,
    TimelineEventView,
    TimelineRelationView,
    TimelineView,
)

router = APIRouter()


class TimeView(BaseModel):
    """Normalised time of an event (ISO 8601 value plus its anchor)."""

    type: str | None = None
    value: str | None = None
    anchor_event_id: str | None = None


class EventView(BaseModel):
    """One timeline event."""

    event_id: str
    event_type: str
    subject_id: str | None = None
    fact_ids: list[str] = []
    time: TimeView | None = None
    description: str | None = None


class RelationView(BaseModel):
    """One directed relation between two events."""

    source_event_id: str
    target_event_id: str
    relation_type: str


class TimelineResponse(BaseModel):
    """A document's clinical timeline."""

    document_id: str
    events: list[EventView] = []
    relations: list[RelationView] = []


class ConflictClaimResponse(BaseModel):
    """One side of a stored conflict."""

    fact_id: str
    field_id: str
    raw_value: str
    quote: str
    span: list[int]
    polarity: str
    scope: str


class ConflictResponse(BaseModel):
    """One stored intra-document conflict."""

    conflict_id: str
    document_id: str
    conflict_type: str
    status: str
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    claims: list[ConflictClaimResponse] = []


class ConflictListResponse(BaseModel):
    """Conflicts of one document."""

    document_id: str
    conflicts: list[ConflictResponse] = []


def _event_view(event: TimelineEventView) -> EventView:
    time = (
        TimeView(type=event.time_type, value=event.time_value, anchor_event_id=event.anchor_event_id)
        if event.time_type or event.time_value
        else None
    )
    return EventView(
        event_id=event.event_id,
        event_type=event.event_type,
        subject_id=event.subject_id,
        fact_ids=list(event.fact_ids),
        time=time,
        description=event.description,
    )


def _relation_view(relation: TimelineRelationView) -> RelationView:
    return RelationView(
        source_event_id=relation.source_event_id,
        target_event_id=relation.target_event_id,
        relation_type=relation.relation_type,
    )


def _conflict_view(conflict: ConflictView) -> ConflictResponse:
    return ConflictResponse(
        conflict_id=conflict.conflict_id,
        document_id=conflict.document_id,
        conflict_type=conflict.conflict_type,
        status=conflict.status,
        resolved_by=conflict.resolved_by,
        resolved_at=conflict.resolved_at,
        claims=[_claim_view(claim) for claim in conflict.claims],
    )


def _claim_view(claim: ConflictClaimView) -> ConflictClaimResponse:
    return ConflictClaimResponse(
        fact_id=claim.fact_id,
        field_id=claim.field_id,
        raw_value=claim.raw_value,
        quote=claim.quote,
        span=list(claim.span),
        polarity=claim.polarity,
        scope=claim.scope,
    )


@router.get("/{document_id}/timeline", response_model=TimelineResponse)
async def get_document_timeline(
    document_id: str,
    store: FactChainReadStore = Depends(get_fact_chain_read_store),
    _api_key: str | None = Depends(require_api_key),
) -> TimelineResponse:
    """Return one document's clinical events and their relations."""
    timeline: TimelineView = await store.get_timeline(document_id)
    if not timeline.events:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="document timeline not found")
    return TimelineResponse(
        document_id=timeline.document_id,
        events=[_event_view(event) for event in timeline.events],
        relations=[_relation_view(relation) for relation in timeline.relations],
    )


@router.get("/{document_id}/conflicts", response_model=ConflictListResponse)
async def get_document_conflicts(
    document_id: str,
    conflict_status: Literal["unresolved", "resolved"] | None = Query(
        None,
        alias="status",
        description="Filter by review status; omit to return every conflict",
    ),
    store: FactChainReadStore = Depends(get_fact_chain_read_store),
    _api_key: str | None = Depends(require_api_key),
) -> ConflictListResponse:
    """Return one document's detected conflicts, newest pipeline first."""
    conflicts = await store.get_conflicts(document_id, status=conflict_status)
    return ConflictListResponse(
        document_id=document_id,
        conflicts=[_conflict_view(conflict) for conflict in conflicts],
    )


__all__ = [
    "ConflictListResponse",
    "ConflictResponse",
    "EventView",
    "RelationView",
    "TimelineResponse",
]
