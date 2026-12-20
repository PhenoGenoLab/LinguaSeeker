"""Tests for node-level progress recorded by the LangGraph topology."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import openai
import pytest

from src.api.v1.pipeline import _phase_detail_to_response
from src.pipeline.graph.phases.acquisition import AcquisitionAdapter
from src.pipeline.skills.acquisition.service import AcquisitionSkill
from src.runs import RetryablePhaseExecutor
from src.runs.contracts import (
    stage_name,
    stage_status_field,
    PermanentPhaseError,
    PhaseStatus,
    PhaseStatusDetail,
    PipelineGraphState,
    PipelineMode,
    SourceType,
)
from src.pipeline.graph.progress import NodeProgress, record_node
from src.pipeline.graph.topology import PipelineOrchestrator


def _state() -> PipelineGraphState:
    return PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
    )


def _orchestrator(retry: MagicMock) -> PipelineOrchestrator:
    adapters = {stage_name(n): MagicMock(run=AsyncMock()) for n in range(1, 5)}
    persistence = MagicMock(save=AsyncMock())
    return PipelineOrchestrator(adapters, persistence, retry)


def test_record_node_preserves_existing_summary() -> None:
    status = PhaseStatusDetail(status=PhaseStatus.COMPLETED, summary={"facts": 2})

    record_node(status, NodeProgress(node="acquisition", status="completed", detail="ok"))

    assert status.summary == {
        "facts": 2,
        "nodes": [
            {
                "node": "acquisition",
                "status": "completed",
                "started_at": None,
                "completed_at": None,
                "duration_seconds": None,
                "detail": "ok",
            }
        ],
    }


def test_record_node_appends_multiple_entries() -> None:
    status = PhaseStatusDetail(status=PhaseStatus.COMPLETED)
    record_node(status, NodeProgress(node="acquisition", status="completed"))
    record_node(status, NodeProgress(node="acquisition", status="completed"))

    assert [node["status"] for node in status.summary["nodes"]] == ["completed", "completed"]


def test_failed_node_tolerates_malformed_started_at() -> None:
    node = NodeProgress.failed("acquisition", started_at="not-a-timestamp", detail="PermanentPhaseError")

    assert node.duration_seconds is None
    assert node.completed_at is not None


@pytest.mark.asyncio
async def test_successful_phase_records_completed_node() -> None:
    result = _state()
    result.acquisition_status = PhaseStatusDetail(
        status=PhaseStatus.COMPLETED,
        started_at="2026-11-18T10:00:00",
        completed_at="2026-11-18T10:00:01",
        duration_seconds=1.0,
        summary={"pdf": "/tmp/a.pdf"},
    )
    retry = MagicMock(execute_with_retry=AsyncMock(return_value=result))
    orchestrator = _orchestrator(retry)

    updated = await orchestrator._node_acquisition(_state())

    nodes = updated.acquisition_status.summary["nodes"]
    assert nodes == [
        {
            "node": "acquisition",
            "status": "completed",
            "started_at": "2026-11-18T10:00:00",
            "completed_at": "2026-11-18T10:00:01",
            "duration_seconds": 1.0,
            "detail": "",
        }
    ]
    assert updated.acquisition_status.summary["pdf"] == "/tmp/a.pdf"


@pytest.mark.asyncio
async def test_full_run_records_one_node_per_phase() -> None:
    state = _state()
    for phase in range(1, 5):
        setattr(
            state,
            stage_status_field(phase),
            PhaseStatusDetail.complete(started_at="2026-11-18T10:00:00", summary={"phase": phase}),
        )
    retry = MagicMock(execute_with_retry=AsyncMock(return_value=state))
    orchestrator = _orchestrator(retry)

    updated = await orchestrator.run(state)

    assert updated.pipeline_status.value == "completed"
    for phase in range(1, 5):
        summary = getattr(updated, stage_status_field(phase)).summary
        assert summary["phase"] == phase
        assert [node["node"] for node in summary["nodes"]] == [stage_name(phase)]
        assert summary["nodes"][0]["status"] == "completed"


@pytest.mark.asyncio
async def test_failed_phase_records_failed_node() -> None:
    retry = MagicMock(execute_with_retry=AsyncMock(side_effect=PermanentPhaseError("boom", phase=1)))
    orchestrator = _orchestrator(retry)

    updated = await orchestrator._node_acquisition(_state())

    assert updated.acquisition_status.status == PhaseStatus.FAILED
    node = updated.acquisition_status.summary["nodes"][0]
    assert node["node"] == "acquisition"
    assert node["status"] == "failed"
    assert node["detail"] == "PermanentPhaseError"


@pytest.mark.asyncio
@pytest.mark.parametrize("statuses", [(404,), (429, 404), (503, 404)])
async def test_acquisition_does_not_retry_model_configuration_failure(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[int, ...],
) -> None:
    """Exercise the worker and public failure contract with gateway HTTP responses."""
    requests: list[int] = []

    def gateway(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["model"] == "acquisition-model"
        if len(requests) == len(statuses):
            pytest.fail("The worker repeated a permanent model error")
        status = statuses[len(requests)]
        requests.append(status)
        code = "model_not_found" if status == 404 else "gateway_unavailable"
        return httpx.Response(
            status,
            headers={"x-request-id": "gateway-request-123"},
            json={"error": {"code": code, "message": "private provider routing details"}},
        )

    client_type = openai.AsyncClient
    async with httpx.AsyncClient(transport=httpx.MockTransport(gateway)) as http_client:
        monkeypatch.setattr(
            openai, "AsyncClient",
            lambda **kwargs: client_type(http_client=http_client, max_retries=0, **kwargs),
        )
        cfg = SimpleNamespace(llm=SimpleNamespace(
            model="acquisition-model", base_url="https://example.test/v1", all_api_keys=["test-key"],
        ))
        skill = AcquisitionSkill(cfg=cfg, service=SimpleNamespace(acquire=AsyncMock()))
        downstream = {stage_name(n): MagicMock(run=AsyncMock()) for n in range(2, 5)}
        orchestrator = PipelineOrchestrator(
            {"acquisition": AcquisitionAdapter(skill), **downstream},
            MagicMock(save=AsyncMock()),
            RetryablePhaseExecutor(max_retries=2, backoff_base=0),
        )
        state = _state()
        state.source_type = SourceType.ONLINE
        state.query = "FLCN renal cancer literature"
        failed = await orchestrator.run(state)

    assert requests == list(statuses)
    assert failed.pipeline_status == "failed"
    assert failed.error_phase == 1
    assert failed.parsing_status.status is PhaseStatus.PENDING
    assert "private provider routing details" not in (failed.error_message or "")
    response = _phase_detail_to_response(PhaseStatusDetail.model_validate_json(
        failed.acquisition_status.model_dump_json(),
    ))
    assert response.error is not None
    assert response.error.code == "model_configuration"
    assert response.error.retryable is False
    assert response.error.message == "The acquisition model is unavailable with the current settings."
