"""Tests for pipeline API routes."""

import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, MagicMock, patch
from src.runs.contracts import (
    PipelineGraphState,
    AcquisitionOutput,
    ParseOutput,
    TranslationExtractionOutput,
    StandardizationOutput,
    PhaseErrorDetail,
    PhaseStatus,
    PipelineMode,
    SourceType,
    PipelineStatus,
    PhaseStatusDetail,
    SkipStandardizationReason,
)


@pytest.fixture(autouse=True)
def reset_pipeline_rate_limiter():
    """Keep pipeline API behavior tests isolated from shared rate-limit state."""
    from src.api import rate_limit

    rate_limit.limiter._storage.reset()
    yield
    rate_limit.limiter._storage.reset()


@pytest.mark.asyncio
async def test_pipeline_run_injects_content_to_state(async_client):
    """POST /api/v1/pipeline/run injects base64 content into state via temp file."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value=None)
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        # Patch aiofiles.open to avoid writing real files to disk
        mock_file = AsyncMock()
        mock_file.__aenter__ = AsyncMock(return_value=mock_file)
        mock_file.__aexit__ = AsyncMock(return_value=False)
        mock_file.write = AsyncMock()
        with patch("src.api.v1.pipeline.aiofiles.open", return_value=mock_file):
            await async_client.post(
                "/api/v1/pipeline/run",
                json={
                    "source_type": "local",
                    "filename": "test.pdf",
                    "content_base64": "dGVzdA==",  # "test"
                    "mode": "full",
                },
            )

        # Verify start() was called with state containing upload_file_path
        call_args = mock_runner.start.call_args
        initial_state = call_args[0][0]
        assert initial_state.upload_file_path is not None
        assert initial_state.upload_file_path.endswith("test.pdf")


@pytest.mark.asyncio
async def test_post_pipeline_run(async_client: AsyncClient):
    """POST /api/v1/pipeline/run accepts request and returns run ID."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value=None)
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        # Mock aiofiles.open to avoid writing real files
        mock_file = AsyncMock()
        mock_file.__aenter__ = AsyncMock(return_value=mock_file)
        mock_file.__aexit__ = AsyncMock(return_value=False)
        mock_file.write = AsyncMock()
        with patch("src.api.v1.pipeline.aiofiles.open", return_value=mock_file):
            response = await async_client.post(
                "/api/v1/pipeline/run",
                json={
                    "source_type": "local",
                    "filename": "test.pdf",
                    "content_base64": "dGVzdA==",
                    "mode": "full",
                },
            )

        assert response.status_code == 202
        data = response.json()
        assert "processing_run_id" in data
        assert "status_url" in data
        assert data["status"] == "accepted"


@pytest.mark.asyncio
async def test_post_pipeline_run_injects_review_reject_policy_to_state(
    async_client: AsyncClient,
):
    """POST /api/v1/pipeline/run carries review reject policy into graph state."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value=None)
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "test.md",
                "pre_parsed_markdown": "biomedical source text",
                "mode": "full",
                "ablation_disable_grounding": True,
                "review_reject_policy": "tristate_review",
            },
        )

    assert response.status_code == 202
    initial_state = mock_runner.start.call_args.args[0]
    assert initial_state.ablation_disable_grounding is True
    assert initial_state.review_reject_policy == "tristate_review"


@pytest.mark.asyncio
async def test_post_pipeline_run_injects_extraction_track_mode_to_state(
    async_client: AsyncClient,
):
    """POST /api/v1/pipeline/run carries extraction track mode into graph state."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value=None)
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "test.md",
                "pre_parsed_markdown": "biomedical source text",
                "mode": "full",
                "extraction_track_mode": "english_pivot",
            },
        )

    assert response.status_code == 202
    initial_state = mock_runner.start.call_args.args[0]
    assert initial_state.extraction_track_mode == "english_pivot"


@pytest.mark.asyncio
async def test_get_pipeline_status(async_client: AsyncClient):
    """GET /api/v1/pipeline/runs/{id}/status returns per-phase details."""
    mock_state = PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.RUNNING,
        acquisition_status=PhaseStatusDetail(
            status=PhaseStatus.COMPLETED,
            started_at="2026-05-29T10:00:00",
            completed_at="2026-05-29T10:01:00",
            duration_seconds=60.0,
        ),
        parsing_status=PhaseStatusDetail(
            status=PhaseStatus.RUNNING,
            started_at="2026-05-29T10:01:01",
        ),
    )

    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=mock_state)
        mock_get_runner.return_value = mock_runner

        response = await async_client.get("/api/v1/pipeline/runs/run-123/status")

        assert response.status_code == 200
        data = response.json()
        assert data["processing_run_id"] == "run-123"
        assert data["pipeline_status"] == "running"
        assert data["phases"]["acquisition"]["status"] == "completed"
        assert data["phases"]["acquisition"]["duration_seconds"] == 60.0
        assert data["phases"]["parsing"]["status"] == "running"
        assert data["current_phase"] == "parsing"


@pytest.mark.asyncio
async def test_get_pipeline_status_shows_skip_reason(async_client: AsyncClient):
    """Status response includes skip_standardization_reason when set."""
    mock_state = PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.COMPLETED,
        acquisition_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        parsing_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        fact_chain_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        standardization_status=PhaseStatusDetail(
            status=PhaseStatus.SKIPPED,
            summary={"reason": "not_relevant"},
        ),
        skip_standardization_reason=SkipStandardizationReason.NOT_RELEVANT,
    )

    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=mock_state)
        mock_get_runner.return_value = mock_runner

        response = await async_client.get("/api/v1/pipeline/runs/run-123/status")

        assert response.status_code == 200
        data = response.json()
        assert data["skip_standardization_reason"] == "not_relevant"
        assert data["phases"]["standardization"]["status"] == "skipped"
        assert data["phases"]["standardization"]["summary"]["reason"] == "not_relevant"


@pytest.mark.asyncio
async def test_get_pipeline_status_not_found(async_client: AsyncClient):
    """GET /api/v1/pipeline/runs/{id}/status returns 404 for unknown run."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.get("/api/v1/pipeline/runs/unknown-run/status")

        assert response.status_code == 404


@pytest.mark.asyncio
async def test_post_pipeline_run_phase_mode_validation(async_client: AsyncClient):
    """POST /api/v1/pipeline/run with mode=phase requires target_phase."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "mode": "phase",
                # Missing target_phase
            },
        )

        assert response.status_code == 422


@pytest.mark.asyncio
async def test_post_pipeline_run_phase_rerun_resets_target_phase(async_client: AsyncClient):
    """Phase rerun resets target phase state before handing it to runner."""
    existing_state = PipelineGraphState(
        processing_run_id="7a77bbd1-ce2a-48d5-8d12-251512c6bdaf",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.FAILED,
        acquisition_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        parsing_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        fact_chain_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        standardization_status=PhaseStatusDetail(
            status=PhaseStatus.FAILED,
            started_at="2026-06-23T09:00:00",
            completed_at="2026-06-23T09:01:00",
            duration_seconds=60.0,
            error=PhaseErrorDetail(
                message="Invalid state transition",
                retryable=False,
                attempt=1,
                max_retries=1,
            ),
            summary={"matches": 0},
        ),
        acquisition_output=AcquisitionOutput(pdf_path="/tmp/input.pdf"),
        parsing_output=ParseOutput(
            md_path="/tmp/output.md",
            metadata_path="/tmp/metadata.json",
            output_dir="/tmp/parsing",
        ),
        fact_chain_output=TranslationExtractionOutput(
            output_dir="/tmp/fact_chain",
            original_json_path="/tmp/original.json",
            translated_json_path="/tmp/translated.json",
            source_language="zh",
            extraction_result_path="/tmp/extraction_result.json",
        ),
        standardization_output=StandardizationOutput(
            match_count=1,
            standardized_count=1,
            ambiguous_count=0,
            unmapped_count=0,
        ),
        error_message="Pipeline failed: Invalid state transition",
        error_phase=3,
        completed_at="2026-06-23T09:01:00",
    )

    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=existing_state)
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "mode": "phase",
                "target_phase": 3,
                "processing_run_id": existing_state.processing_run_id,
            },
        )

    assert response.status_code == 202
    initial_state = mock_runner.start.call_args[0][0]
    assert initial_state.pipeline_status == PipelineStatus.PENDING
    assert initial_state.acquisition_status.status == PhaseStatus.COMPLETED
    assert initial_state.parsing_status.status == PhaseStatus.COMPLETED
    assert initial_state.fact_chain_status == PhaseStatusDetail()
    assert initial_state.standardization_status == PhaseStatusDetail()
    assert initial_state.acquisition_output == existing_state.acquisition_output
    assert initial_state.parsing_output == existing_state.parsing_output
    assert initial_state.fact_chain_output is None
    assert initial_state.standardization_output is None
    assert initial_state.skip_standardization_reason is None
    assert initial_state.error_message is None
    assert initial_state.error_phase is None
    assert initial_state.completed_at is None


@pytest.mark.asyncio
async def test_post_pipeline_run_local_requires_content(async_client: AsyncClient):
    """POST with source_type=local requires content_base64 (N1 fix)."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_get_runner.return_value = mock_runner

        # Missing content_base64 entirely
        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "mode": "full",
            },
        )
        assert response.status_code == 422

        # filename-only without content_base64 also rejected
        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "test.pdf",
                "mode": "full",
            },
        )
        assert response.status_code == 422


@pytest.mark.asyncio
async def test_post_pipeline_run_online_requires_query_or_identifiers(async_client: AsyncClient):
    """POST with source_type=online requires query or identifiers (N1 fix)."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "online",
                "mode": "full",
                # Missing query and identifiers
            },
        )

        assert response.status_code == 422


@pytest.mark.asyncio
async def test_post_pipeline_run_target_phase_range_validation(async_client: AsyncClient):
    """POST with target_phase outside 1-4 range is rejected (N2 fix)."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "content_base64": "dGVzdA==",
                "mode": "phase",
                "target_phase": 5,  # Invalid: out of range
            },
        )

        assert response.status_code == 422


@pytest.mark.asyncio
async def test_post_pipeline_run_duplicate_prevention(async_client: AsyncClient):
    """Local uploads deduplicate active runs by content hash, not filename."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.is_running_for_source = AsyncMock(return_value=True)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value="abc123")
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "test.pdf",
                "content_base64": "dGVzdA==",
                "mode": "full",
            },
        )

        assert response.status_code == 409
        mock_runner.is_running_for_source.assert_awaited_once_with("content:abc123", owner_user_id=None)


@pytest.mark.asyncio
async def test_post_pipeline_run_skips_cache_and_dedup_when_switches_disabled(async_client: AsyncClient):
    """Disabled runtime switches skip content-hash cache and active-run dedup."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.processing_cache_enabled = False
        mock_runner.duplicate_run_prevention_enabled = False
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=True)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value="abc123")
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "same.md",
                "pre_parsed_markdown": "biomedical source text",
                "mode": "full",
            },
        )

    assert response.status_code == 202
    mock_runner.compute_initial_content_hash.assert_not_awaited()
    mock_runner.check_processing_cache.assert_not_awaited()
    mock_runner.is_running_for_source.assert_not_awaited()
    mock_runner.start.assert_awaited_once()


@pytest.mark.asyncio
async def test_post_pipeline_run_cache_disabled_dedup_enabled_still_hashes_source(async_client: AsyncClient):
    """Dedup can use content hash without checking completed-result cache."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.processing_cache_enabled = False
        mock_runner.duplicate_run_prevention_enabled = True
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value="abc123")
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "same.md",
                "pre_parsed_markdown": "biomedical source text",
                "mode": "full",
            },
        )

    assert response.status_code == 202
    mock_runner.compute_initial_content_hash.assert_awaited_once()
    mock_runner.check_processing_cache.assert_not_awaited()
    mock_runner.is_running_for_source.assert_awaited_once_with("content:abc123", owner_user_id=None)


@pytest.mark.asyncio
async def test_post_pipeline_run_same_filename_different_hash_not_blocked(async_client: AsyncClient):
    """Same filename should not block active runs when content hash differs."""
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value="different-hash")
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "same.pdf",
                "content_base64": "dGVzdA==",
                "mode": "full",
            },
        )

    assert response.status_code == 202
    initial_state = mock_runner.start.call_args[0][0]
    assert initial_state.source_key == "content:different-hash"
    mock_runner.is_running_for_source.assert_awaited_once_with("content:different-hash", owner_user_id=None)


@pytest.mark.asyncio
async def test_post_pipeline_run_accepts_extraction_target(async_client: AsyncClient):
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.start = AsyncMock(return_value=MagicMock())
        mock_runner.is_running_for_source = AsyncMock(return_value=False)
        mock_runner.compute_initial_content_hash = AsyncMock(return_value=None)
        mock_runner.check_processing_cache = AsyncMock(return_value=None)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "filename": "abca3.md",
                "pre_parsed_markdown": "ABCA3 and CFTR are discussed.",
                "target": {
                    "gene_symbol": "ABCA3",
                    "disease_name": "ABCA3 deficiency",
                    "variant_hgvs_p": "p.Q215*",
                    "clingen_entry_id": "CGGV:0001",
                },
                "mode": "full",
            },
        )

    assert response.status_code == 202
    state = mock_runner.start.call_args[0][0]
    assert state.extraction_target.gene_symbol == "ABCA3"
    assert "gene=ABCA3" in state.source_key


@pytest.mark.asyncio
async def test_post_pipeline_run_duplicate_source_key_race_returns_409(async_client: AsyncClient):
    """POST returns 409 when unique source_key constraint catches a race."""
    from src.utils.exceptions import DuplicateRunError

    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        runner = MagicMock()
        runner.is_running_for_source = AsyncMock(return_value=False)
        runner.compute_initial_content_hash = AsyncMock(return_value=None)
        runner.check_processing_cache = AsyncMock(return_value=None)
        runner.start = AsyncMock(side_effect=DuplicateRunError("duplicate source_key"))
        mock_get_runner.return_value = runner

        response = await async_client.post(
            "/api/v1/pipeline/run",
            json={
                "source_type": "local",
                "mode": "full",
                "filename": "same.pdf",
                "content_base64": "JVBERi0xLjQK",
            },
        )

    assert response.status_code == 409


@pytest.mark.asyncio
async def test_get_standardized_entities(async_client: AsyncClient):
    """GET /api/v1/pipeline/runs/{id}/standardized-entities returns Phase 4 details."""
    from src.core.tools.standardization.contracts import (
        StandardizedEntityList,
        StandardizedEntitySummary,
    )

    mock_state = PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.COMPLETED,
    )
    mock_entities = StandardizedEntityList(
        items=(
            StandardizedEntitySummary(
                entity_id="entity-1",
                entity_type="gene",
                external_id="HGNC:4296",
                display_name="GLA",
                standardization_status="standardized",
                raw_texts=("GLA",),
                occurrence_count=155,
            ),
        )
    )

    with (
        patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner,
        patch("src.api.wiring.PostgresEvidenceStore") as mock_store_cls,
    ):
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=mock_state)
        mock_get_runner.return_value = mock_runner
        mock_store = MagicMock()
        mock_store.list_standardized_entities = AsyncMock(return_value=mock_entities)
        mock_store_cls.return_value = mock_store

        response = await async_client.get("/api/v1/pipeline/runs/run-123/standardized-entities")

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["display_name"] == "GLA"
    assert data["items"][0]["external_id"] == "HGNC:4296"
    assert data["items"][0]["occurrence_count"] == 155
    mock_store.list_standardized_entities.assert_awaited_once_with(processing_run_id="run-123")


@pytest.mark.asyncio
async def test_get_pipeline_observability_returns_manifest(
    async_client: AsyncClient,
    tmp_path,
):
    """GET /pipeline/runs/{id}/observability exposes models, prompts, and artifacts."""
    from src.core.shared.tools.fact_chain.contracts import (
        ChainConfig,
        ChainRun,
        PromptVersions,
    )

    chain_path = tmp_path / "chain_run.json"
    chain_path.write_text(
        ChainRun(
            document_id="doc-123",
            source_hash="source-sha",
            language="zh",
            config=ChainConfig(
                extract_model="extract-model",
                verify_model="verify-model",
                translate_model="translate-model",
            ),
            prompt_versions=PromptVersions(
                extract="extract-v1",
                verify="verify-v1",
                translate="translate-v1",
                presentation="presentation-v1",
            ),
        ).model_dump_json(),
        encoding="utf-8",
    )
    state = PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-123",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.COMPLETED,
        acquisition_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        parsing_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        fact_chain_status=PhaseStatusDetail(
            status=PhaseStatus.COMPLETED,
            summary={"translation": {"provider": "tokenhub.example", "model": "mt-model"}},
        ),
        standardization_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
        fact_chain_output=TranslationExtractionOutput(
            output_dir=str(tmp_path),
            original_json_path=str(tmp_path / "original.json"),
            translated_json_path=str(tmp_path / "translated.json"),
            source_language="zh",
            extraction_result_path=str(tmp_path / "extraction.json"),
            chain_run_path=str(chain_path),
            source_facts_path=str(tmp_path / "facts.jsonl"),
        ),
    )
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=state)
        mock_get_runner.return_value = mock_runner

        response = await async_client.get("/api/v1/pipeline/runs/run-123/observability")

    assert response.status_code == 200
    data = response.json()
    assert data["source_hash"] == "source-sha"
    assert data["prompt_versions"]["extract"] == "extract-v1"
    assert {model["stage"] for model in data["models"]} >= {
        "fact_chain.extract",
        "fact_chain.verify",
        "fact_chain.translate",
        "full_text_translation",
    }
    assert any(artifact["key"] == "chain_run" and artifact["exists"] for artifact in data["artifacts"])


@pytest.mark.asyncio
async def test_list_pipeline_runs_forwards_group_duplicates(async_client: AsyncClient):
    """GET /pipeline/runs supports collapsing repeated source/target runs."""
    from src.runs.contracts import RunSummary

    summary = RunSummary(
        processing_run_id="run-123",
        owner_user_id=None,
        pipeline_status="completed",
        source_key="GLA.pdf|gene=GLA",
        started_at="2026-11-30T10:00:00",
        completed_at="2026-11-30T10:01:00",
        title="GLA.pdf",
        current_phase=None,
        completed_phases=4,
        total_phases=4,
        duplicate_count=7,
        error_phase=3,
    )
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.list_runs = AsyncMock(return_value=([summary], 1))
        mock_get_runner.return_value = mock_runner

        response = await async_client.get(
            "/api/v1/pipeline/runs",
            params={"group_duplicates": "true", "limit": 20},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["items"][0]["duplicate_count"] == 7
    assert data["items"][0]["error_phase"] == 3
    assert mock_runner.list_runs.await_args.kwargs["group_duplicates"] is True


@pytest.mark.asyncio
async def test_archive_pipeline_run_updates_terminal_state(async_client: AsyncClient):
    """POST /pipeline/runs/{id}/archive toggles archived_at and persists state."""
    state = PipelineGraphState(
        processing_run_id="run-archive",
        source_document_id="doc-1",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.COMPLETED,
    )
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=state)
        mock_runner.save_state = AsyncMock()
        mock_get_runner.return_value = mock_runner

        response = await async_client.post(
            "/api/v1/pipeline/runs/run-archive/archive",
            params={"archived": "true"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["archived"] is True
    assert data["archived_at"]
    saved_state = mock_runner.save_state.await_args.args[0]
    assert saved_state.archived_at == data["archived_at"]


@pytest.mark.asyncio
async def test_pipeline_audit_includes_translation_event(async_client: AsyncClient):
    """GET /api/v1/pipeline/audit exposes phases plus the translation stage."""
    state = PipelineGraphState(
        processing_run_id="11111111-1111-1111-1111-111111111111",
        source_document_id="22222222-2222-2222-2222-222222222222",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.COMPLETED,
        created_at="2026-11-30T10:00:00",
        started_at="2026-11-30T10:00:00",
        completed_at="2026-11-30T10:05:00",
        acquisition_status=PhaseStatusDetail(
            status=PhaseStatus.COMPLETED,
            started_at="2026-11-30T10:00:00",
            completed_at="2026-11-30T10:01:00",
            duration_seconds=60.0,
        ),
        parsing_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED, duration_seconds=60.0),
        fact_chain_status=PhaseStatusDetail(
            status=PhaseStatus.COMPLETED,
            started_at="2026-11-30T10:02:00",
            completed_at="2026-11-30T10:04:00",
            duration_seconds=120.0,
            summary={
                "translation": {
                    "status": "completed",
                    "provider": "tokenhub",
                    "model": "hy-mt3-pro",
                    "duration_seconds": 41.5,
                    "block_coverage": 0.9,
                    "untranslated_cjk_ratio": 0.0,
                    "redaction_count": 2,
                    "terminology_hits": 8,
                    "terminology_size": 10,
                    "warnings": ["long segment"],
                }
            },
        ),
        standardization_status=PhaseStatusDetail(status=PhaseStatus.COMPLETED),
    )
    with patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner:
        mock_runner = MagicMock()
        mock_runner.list_states_for_audit = AsyncMock(return_value=[state])
        mock_get_runner.return_value = mock_runner

        response = await async_client.get("/api/v1/pipeline/audit")

    assert response.status_code == 200
    items = response.json()["items"]
    translation = next(item for item in items if item["kind"] == "translation")
    assert translation["provider"] == "tokenhub"
    assert translation["model"] == "hy-mt3-pro"
    assert translation["duration_seconds"] == 41.5
    assert translation["status"] == "completed"
    assert translation["metadata"]["block_coverage"] == 0.9
    assert any(item["phase"] == "acquisition" for item in items)


@pytest.mark.asyncio
async def test_pipeline_audit_rejects_invalid_document_id(async_client: AsyncClient):
    response = await async_client.get(
        "/api/v1/pipeline/audit",
        params={"source_document_id": "not-a-uuid"},
    )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_cancel_pipeline_run_cancels_active_task(async_client: AsyncClient):
    """POST /runs/{id}/cancel asks the runner to cancel and reports progress."""
    state = PipelineGraphState(
        processing_run_id="run-123",
        source_document_id="doc-456",
        mode=PipelineMode.FULL,
        source_type=SourceType.LOCAL,
        pipeline_status=PipelineStatus.RUNNING,
    )
    with (
        patch("src.api.v1.pipeline.get_pipeline_runner") as mock_get_runner,
        patch("src.api.v1.pipeline.get_job_queue", return_value=None),
    ):
        mock_runner = MagicMock()
        mock_runner.get_last_state = AsyncMock(return_value=state)
        mock_runner.cancel_run = AsyncMock(return_value=True)
        mock_get_runner.return_value = mock_runner

        response = await async_client.post("/api/v1/pipeline/runs/run-123/cancel")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelling"
    mock_runner.cancel_run.assert_awaited_once_with("run-123")
