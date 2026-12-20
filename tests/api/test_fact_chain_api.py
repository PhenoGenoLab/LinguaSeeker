"""Fact-chain read API: timeline and conflicts for one document."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from src.api.deps import get_fact_chain_read_store
from src.ports.fact_chain import (
    ConflictClaimView,
    ConflictView,
    TimelineEventView,
    TimelineRelationView,
    TimelineView,
)


class FakeReadStore:
    """In-memory stand-in for the PostgreSQL read store."""

    def __init__(self, timeline: TimelineView, conflicts: tuple[ConflictView, ...]) -> None:
        self.timeline = timeline
        self.conflicts = conflicts
        self.status_filters: list[str | None] = []

    async def get_timeline(self, document_id: str) -> TimelineView:
        return self.timeline

    async def get_conflicts(self, document_id: str, *, status: str | None = None) -> tuple[ConflictView, ...]:
        self.status_filters.append(status)
        if status is None:
            return self.conflicts
        return tuple(conflict for conflict in self.conflicts if conflict.status == status)


def make_timeline(document_id: str) -> TimelineView:
    return TimelineView(
        document_id=document_id,
        events=(
            TimelineEventView(
                event_id="E-1",
                event_type="ADMISSION",
                subject_id="patient-1",
                fact_ids=("F-1",),
                time_type="absolute",
                time_value="2021-03",
                description="ADMISSION: 48 anos",
            ),
            TimelineEventView(
                event_id="E-2",
                event_type="CLINICAL_WORSENING",
                subject_id="patient-1",
                fact_ids=("F-2",),
                time_type="relative",
                time_value="P2W",
                anchor_event_id="E-1",
            ),
        ),
        relations=(TimelineRelationView("E-2", "E-1", "AFTER"),),
    )


def make_conflicts(document_id: str) -> tuple[ConflictView, ...]:
    return (
        ConflictView(
            conflict_id="C-1",
            document_id=document_id,
            conflict_type="section_contradiction",
            status="unresolved",
            claims=(
                ConflictClaimView(
                    fact_id="F-1",
                    field_id="B.treatment",
                    raw_value="transplante pulmonar",
                    quote="encaminhado para transplante pulmonar",
                    span=(0, 40),
                    polarity="positive",
                    scope="current_case",
                ),
                ConflictClaimView(
                    fact_id="F-2",
                    field_id="B.treatment",
                    raw_value="transplante hepático",
                    quote="encaminhado para transplante hepático",
                    span=(50, 90),
                    polarity="positive",
                    scope="general_background",
                ),
            ),
        ),
        ConflictView(
            conflict_id="C-2",
            document_id=document_id,
            conflict_type="table_text_mismatch",
            status="resolved",
            resolved_by="reviewer-1",
            resolved_at=datetime(2026, 12, 12, tzinfo=timezone.utc),
        ),
    )


@pytest_asyncio.fixture()
async def client_with_store(tmp_path):
    from src.core.config import Settings

    store = FakeReadStore(make_timeline("doc-1"), make_conflicts("doc-1"))
    mock_settings = Settings(api_key="")

    with (
        patch("src.core.config.get_config") as mock_cfg,
        patch("src.api.auth.get_config", mock_cfg),
    ):
        mock_cfg.return_value = mock_settings
        from app.main import create_app

        app = create_app()
        app.dependency_overrides[get_fact_chain_read_store] = lambda: store
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client, store


@pytest.mark.asyncio
async def test_timeline_returns_events_and_relations(client_with_store) -> None:
    client, _ = client_with_store

    response = await client.get("/api/v1/fact-chain/doc-1/timeline")

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_id"] == "doc-1"
    assert [event["event_id"] for event in payload["events"]] == ["E-1", "E-2"]
    assert payload["events"][0]["time"] == {"type": "absolute", "value": "2021-03", "anchor_event_id": None}
    assert payload["events"][1]["time"]["anchor_event_id"] == "E-1"
    assert payload["relations"] == [{"source_event_id": "E-2", "target_event_id": "E-1", "relation_type": "AFTER"}]


@pytest.mark.asyncio
async def test_missing_timeline_is_a_404(client_with_store) -> None:
    client, store = client_with_store
    store.timeline = TimelineView(document_id="doc-1")

    response = await client.get("/api/v1/fact-chain/doc-1/timeline")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_conflicts_can_be_filtered_by_status(client_with_store) -> None:
    client, store = client_with_store

    everything = await client.get("/api/v1/fact-chain/doc-1/conflicts")
    unresolved = await client.get("/api/v1/fact-chain/doc-1/conflicts", params={"status": "unresolved"})

    assert everything.status_code == 200
    assert len(everything.json()["conflicts"]) == 2
    assert [conflict["conflict_id"] for conflict in unresolved.json()["conflicts"]] == ["C-1"]
    assert store.status_filters == [None, "unresolved"]


@pytest.mark.asyncio
async def test_conflict_claims_keep_both_sides(client_with_store) -> None:
    client, _ = client_with_store

    response = await client.get("/api/v1/fact-chain/doc-1/conflicts", params={"status": "unresolved"})

    claim = response.json()["conflicts"][0]["claims"][1]
    assert claim["raw_value"] == "transplante hepático"
    assert claim["scope"] == "general_background"
    assert claim["span"] == [50, 90]


@pytest.mark.asyncio
async def test_conflict_status_filter_rejects_unknown_values(client_with_store) -> None:
    client, _ = client_with_store

    response = await client.get("/api/v1/fact-chain/doc-1/conflicts", params={"status": "maybe"})

    assert response.status_code == 422
