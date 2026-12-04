"""Pipeline orchestrator API routes."""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import aiofiles
from loguru import logger
from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import Request

from src.api.auth import get_current_account
from src.api.deps import get_evidence_store
from src.api.rate_limit import limiter
from src.api.v1.contracts import (
    AcquireDownloadEntryResponse,
    AcquireRequest,
    AcquireResponse,
    PhaseErrorResponse,
    PhaseStatusResponse,
    PhaseSummaryResponse,
    PipelinePhasesResponse,
    PipelineRunListResponse,
    PipelineRunRequest,
    PipelineRunResponse,
    PipelineRunSummaryResponse,
    PipelineStatusResponse,
    PipelineAuditEventListResponse,
    PipelineAuditEventResponse,
    RunArchiveResponse,
    RunArtifactResponse,
    RunCancelResponse,
    RunModelUsageResponse,
    RunObservabilityResponse,
    StandardizedEntityListResponse,
    StandardizedEntityResponse,
)
from src.core.config import get_config
from src.core.foundation.auth.contracts import AuthContext
from src.core.shared.tools.fact_chain.contracts import ChainRun
from src.core.tools.acquisition.contracts import (
    AcquisitionSource,
    DocumentAcquisitionRequest,
)

from src.runs.contracts import (
    stage_output_field,
    stage_status_field,
    PhaseStatus,
    PhaseStatusDetail,
    PipelineGraphState,
    PipelineMode,
    PipelineStatus,
    SourceType,
)
from src.runs import normalize_identifier
from src.runs import RunJobQueue
from src.ports.review import EvidenceQueryStore

router = APIRouter()

_UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data" / "pipeline" / "uploads"


# ── Global pipeline runner (initialized in app lifespan) ─────────────────────

_pipeline_runner = None
_job_queue: RunJobQueue | None = None


def get_pipeline_runner():
    """Get the global pipeline runner instance."""
    global _pipeline_runner
    if _pipeline_runner is None:
        raise RuntimeError("Pipeline runner not initialized")
    return _pipeline_runner


def set_pipeline_runner(runner):
    """Set the global pipeline runner instance."""
    global _pipeline_runner
    _pipeline_runner = runner


def get_job_queue() -> RunJobQueue | None:
    """Get the global job queue repository."""
    return _job_queue


def set_job_queue(jq: RunJobQueue) -> None:
    """Set the global job queue repository."""
    global _job_queue
    _job_queue = jq


# ── Helpers ──────────────────────────────────────────────────────────────────


def _normalize_identifiers(identifiers: list[str]) -> str:
    """Normalize identifiers to a canonical form for dedup.

    Strips whitespace, lowercases, and strips common prefixes like
    'PMID:', 'DOI:', 'PMCID:' to ensure equivalent identifiers
    produce the same key.
    """
    normalized: list[str] = []
    for raw in identifiers:
        normalized.append(normalize_identifier(raw))
    return ",".join(sorted(normalized))


def _build_source_key(body: PipelineRunRequest, content_hash: str | None = None) -> str | None:
    """Build the dedup source key, including extraction target scope when present.

    For online runs with identifiers, identifiers are always the primary key
    (query text varies but the same PMID should deduplicate). Local uploads use
    content hash when available so same filenames do not block different files.
    """
    base_key: str | None = None
    if body.source_type == "local" and content_hash:
        base_key = f"content:{content_hash}"
    elif body.identifiers:
        base_key = _normalize_identifiers(body.identifiers)
    else:
        base_key = body.filename or body.query or None
    if not base_key:
        return None
    if body.extraction_target is None:
        return base_key
    return f"{base_key}|{body.extraction_target.scope_key}"


def _determine_current_phase(state: PipelineGraphState) -> str | None:
    """Determine which phase is currently running."""
    phase_map = {
        "acquisition": state.acquisition_status,
        "parsing": state.parsing_status,
        "fact_chain": state.fact_chain_status,
        "standardization": state.standardization_status,
    }
    for name, detail in phase_map.items():
        if detail.status == PhaseStatus.RUNNING:
            return name
    return None


def _phase_detail_to_response(detail: PhaseStatusDetail) -> PhaseStatusResponse:
    """Convert PhaseStatusDetail to API response model."""
    error_response = None
    if detail.error:
        error_response = PhaseErrorResponse(
            message=detail.error.message,
            retryable=detail.error.retryable,
            attempt=detail.error.attempt,
            max_retries=detail.error.max_retries,
            code=detail.error.code,
        )

    return PhaseStatusResponse(
        status=detail.status.value,
        started_at=detail.started_at,
        completed_at=detail.completed_at,
        duration_seconds=detail.duration_seconds,
        error=error_response,
        summary=PhaseSummaryResponse.model_validate(detail.summary) if detail.summary else None,
        count=detail.summary.get("count") if detail.summary and isinstance(detail.summary.get("count"), int) else None,
    )


def _artifact(key: str, path: str | None) -> RunArtifactResponse | None:
    """Return a path artifact with existence/size facts when it is set."""
    if not path:
        return None
    target = Path(path)
    try:
        exists = target.exists()
        size = target.stat().st_size if exists and target.is_file() else None
    except OSError:
        exists, size = False, None
    return RunArtifactResponse(key=key, path=str(target), exists=exists, size_bytes=size)


def _collect_run_manifest(
    state: PipelineGraphState,
) -> tuple[list[RunArtifactResponse], list[RunModelUsageResponse], str | None, dict[str, str]]:
    """Collect artifact paths and model/prompt identities without model calls."""
    artifacts: list[RunArtifactResponse] = []
    models: list[RunModelUsageResponse] = []
    prompt_versions: dict[str, str] = {}
    source_hash = state.content_hash

    def add(key: str, path: str | None) -> None:
        entry = _artifact(key, path)
        if entry is not None:
            artifacts.append(entry)

    add("upload", state.upload_file_path)
    if state.acquisition_output is not None:
        add("pdf", state.acquisition_output.pdf_path)
    if state.parsing_output is not None:
        add("markdown", state.parsing_output.md_path)
        add("parse_metadata", state.parsing_output.metadata_path)
        add("images", state.parsing_output.images_dir)
        add("parse_output", state.parsing_output.output_dir)
    if state.fact_chain_output is not None:
        fc = state.fact_chain_output
        add("fact_chain_output", fc.output_dir)
        add("original", fc.original_json_path)
        add("translated", fc.translated_json_path)
        add("extraction", fc.extraction_result_path)
        add("chain_run", fc.chain_run_path)
        add("bilingual", fc.bilingual_rows_path)
        add("source_facts", fc.source_facts_path)
        if fc.chain_run_path:
            try:
                run = ChainRun.model_validate_json(Path(fc.chain_run_path).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                run = None
            if run is not None:
                source_hash = run.source_hash or source_hash
                prompt_versions = (
                    {k: str(v) for k, v in run.prompt_versions.model_dump().items()}
                    if run.prompt_versions is not None
                    else {}
                )
                models.extend(
                    [
                        RunModelUsageResponse(
                            stage="fact_chain.extract",
                            model=run.config.extract_model,
                            prompt_version=prompt_versions.get("extract"),
                        ),
                        RunModelUsageResponse(
                            stage="fact_chain.verify",
                            model=run.config.verify_model,
                            prompt_version=prompt_versions.get("verify"),
                        ),
                        RunModelUsageResponse(
                            stage="fact_chain.translate",
                            model=run.config.translate_model,
                            prompt_version=prompt_versions.get("translate"),
                        ),
                    ]
                )
        summary = state.fact_chain_status.summary or {}
        translation = summary.get("translation")
        if isinstance(translation, dict):
            models.append(
                RunModelUsageResponse(
                    stage="full_text_translation",
                    provider=translation.get("provider") if isinstance(translation.get("provider"), str) else None,
                    model=translation.get("model") if isinstance(translation.get("model"), str) else None,
                )
            )

    return artifacts, models, source_hash, prompt_versions


_PHASE_ARTIFACT_KEYS: dict[str, tuple[str, ...]] = {
    "acquisition": ("upload", "pdf"),
    "parsing": ("markdown", "parse_metadata", "images", "parse_output"),
    "fact_chain": (
        "fact_chain_output",
        "original",
        "translated",
        "extraction",
        "chain_run",
        "bilingual",
        "source_facts",
    ),
    "standardization": (),
    "translation": ("translated", "bilingual"),
}


def _collect_pipeline_audit_events(
    state: PipelineGraphState,
) -> list[PipelineAuditEventResponse]:
    """Derive a hash-bound audit timeline from one persisted run state.

    Events are derived instead of stored: the run state is already the
    durable record, and deriving keeps phase/translation facts consistent
    with the manifest shown on the pipeline page.
    """
    artifacts, models, source_hash, _prompt_versions = _collect_run_manifest(state)
    artifact_by_key = {artifact.key: artifact.path for artifact in artifacts}
    title = _state_title(state)

    def phase_artifacts(phase: str) -> list[str]:
        return [
            artifact_by_key[key]
            for key in _PHASE_ARTIFACT_KEYS.get(phase, ())
            if key in artifact_by_key
        ]

    def model_dicts(stage_prefix: str) -> list[dict[str, Any]]:
        return [
            model.model_dump()
            for model in models
            if model.stage == stage_prefix or model.stage.startswith(f"{stage_prefix}.")
        ]

    events: list[PipelineAuditEventResponse] = []
    events.append(
        PipelineAuditEventResponse(
            event_id=f"{state.processing_run_id}:run",
            kind="run",
            processing_run_id=state.processing_run_id,
            source_document_id=state.source_document_id,
            title=title,
            phase="run",
            status=state.pipeline_status.value,
            started_at=state.started_at,
            completed_at=state.completed_at,
            duration_seconds=_compute_elapsed(state.started_at, state.completed_at),
            source_hash=source_hash,
            artifact_paths=[artifact.path for artifact in artifacts],
            error_message=state.error_message,
            metadata={
                "models": [model.model_dump() for model in models],
                "prompt_versions": _prompt_versions,
                "error_phase": state.error_phase,
            },
        )
    )

    phase_details = (
        ("acquisition", state.acquisition_status),
        ("parsing", state.parsing_status),
        ("fact_chain", state.fact_chain_status),
        ("standardization", state.standardization_status),
    )
    for phase, detail in phase_details:
        phase_models = model_dicts(phase)
        first_model = None
        # Pick the first model whose stage belongs to this phase, if any.
        for candidate in models:
            if candidate.stage == phase or candidate.stage.startswith(f"{phase}."):
                first_model = candidate
                break
        events.append(
            PipelineAuditEventResponse(
                event_id=f"{state.processing_run_id}:{phase}",
                kind="phase",
                processing_run_id=state.processing_run_id,
                source_document_id=state.source_document_id,
                title=title,
                phase=phase,
                status=detail.status.value,
                started_at=detail.started_at,
                completed_at=detail.completed_at,
                duration_seconds=detail.duration_seconds,
                provider=first_model.provider if first_model else None,
                model=first_model.model if first_model else None,
                prompt_version=first_model.prompt_version if first_model else None,
                source_hash=source_hash,
                artifact_paths=phase_artifacts(phase),
                error_message=detail.error.message if detail.error else None,
                metadata={"models": phase_models, "summary": detail.summary or {}},
            )
        )

    translation = (state.fact_chain_status.summary or {}).get("translation")
    translation_source = "summary"
    if not isinstance(translation, dict):
        # Older runs persisted only ``full_text_translation`` and the quality
        # payload inside translated.json. Keep the audit timeline complete.
        legacy_status = (state.fact_chain_status.summary or {}).get("full_text_translation")
        if isinstance(legacy_status, str):
            translation = {"status": legacy_status}
            translation_source = "legacy"
            translated_path = (
                state.fact_chain_output.translated_json_path
                if state.fact_chain_output is not None
                else None
            )
            if translated_path:
                try:
                    metadata = json.loads(Path(translated_path).read_text(encoding="utf-8")).get("metadata")
                    quality = metadata.get("translation_quality") if isinstance(metadata, dict) else None
                    if isinstance(quality, dict):
                        translation.update(quality)
                        translation_source = "artifact"
                    elif isinstance(metadata, dict):
                        translation["block_count"] = metadata.get("block_count")
                except (OSError, ValueError):
                    pass
    if isinstance(translation, dict):
        duration = translation.get("duration_seconds")
        events.append(
            PipelineAuditEventResponse(
                event_id=f"{state.processing_run_id}:translation",
                kind="translation",
                processing_run_id=state.processing_run_id,
                source_document_id=state.source_document_id,
                title=title,
                phase="translation",
                status=str(translation.get("status") or "unknown"),
                started_at=state.fact_chain_status.started_at,
                completed_at=state.fact_chain_status.completed_at,
                duration_seconds=float(duration) if isinstance(duration, (int, float)) else None,
                provider=translation.get("provider") if isinstance(translation.get("provider"), str) else None,
                model=translation.get("model") if isinstance(translation.get("model"), str) else None,
                source_hash=source_hash,
                artifact_paths=phase_artifacts("translation"),
                error_message=translation.get("error") if isinstance(translation.get("error"), str) else None,
                metadata={
                    "source": translation_source,
                    "block_count": translation.get("block_count"),
                    "block_coverage": translation.get("block_coverage"),
                    "untranslated_cjk_ratio": translation.get("untranslated_cjk_ratio"),
                    "redaction_count": translation.get("redaction_count"),
                    "terminology_hits": translation.get("terminology_hits"),
                    "terminology_size": translation.get("terminology_size"),
                    "warnings": translation.get("warnings") or [],
                },
            )
        )

    def sort_key(event: PipelineAuditEventResponse) -> str:
        return event.completed_at or event.started_at or state.created_at or ""

    events.sort(key=sort_key, reverse=True)
    return events


def _compute_elapsed(started_at: str | None, completed_at: str | None) -> float | None:
    """Compute elapsed seconds between two ISO timestamps.

    Returns None if started_at is missing. For running pipelines
    (completed_at is None), computes elapsed against current time.
    """
    if not started_at:
        return None
    try:
        start = datetime.fromisoformat(started_at)
        end = datetime.fromisoformat(completed_at) if completed_at else datetime.now()
        return max(0.0, (end - start).total_seconds())
    except (ValueError, TypeError):
        return None


def _state_title(state: PipelineGraphState) -> str | None:
    """Derive a human-readable title from PipelineGraphState."""
    if state.query:
        return state.query[:120]
    if state.identifiers:
        return ", ".join(state.identifiers[:5])
    if state.source_key:
        return state.source_key[:120]
    if state.upload_file_path:
        return PurePosixPath(state.upload_file_path.replace("\\", "/")).name
    return None


def _prepare_phase_rerun_state(
    existing_state: PipelineGraphState,
    target_phase: int,
) -> PipelineGraphState:
    """Reset target/downstream phase state before re-running a phase."""
    updates: dict[str, Any] = {
        "mode": PipelineMode.PHASE,
        "target_phase": target_phase,
        "pipeline_status": PipelineStatus.PENDING,
        "error_message": None,
        "error_phase": None,
        "completed_at": None,
    }
    for phase_num in range(target_phase, 5):
        updates[stage_status_field(phase_num)] = PhaseStatusDetail()
        updates[stage_output_field(phase_num)] = None
    if target_phase == 1:
        updates["acquisition_audit"] = None
    if target_phase <= 3:
        updates["skip_standardization_reason"] = None
    return existing_state.model_copy(deep=True, update=updates)


# ── Routes ───────────────────────────────────────────────────────────────────


@router.post("/acquire", response_model=AcquireResponse)
@limiter.limit("10/minute")
async def acquire_literature(
    request: Request,
    body: AcquireRequest,
    account: AuthContext = Depends(get_current_account),
):
    """Standalone synchronous literature acquisition (Phase 1 only, no pipeline run).

    Searches providers and/or downloads full-text PDFs for the given query or
    identifiers, then returns the download results directly. No pipeline run
    record is created; to continue with parsing/extraction, start a normal
    pipeline run (or a phase run with target_phase=2 reusing the downloaded
    file as a local upload).

    Note: this handler blocks until acquisition finishes (provider timeouts
    apply); prefer `action="search"` for cheap metadata-only lookups.
    """
    # Imported here so tests can patch the service class where it is defined.
    from src.core.tools.acquisition.service import (
        DocumentAcquisitionService,
    )

    backend_root = Path(__file__).resolve().parents[3]
    download_path = str(backend_root / "data" / "acquire")
    Path(download_path).mkdir(parents=True, exist_ok=True)

    service = DocumentAcquisitionService()
    acquisition_request = DocumentAcquisitionRequest(
        source=AcquisitionSource.ONLINE,
        action=body.action,
        query=body.query,
        identifiers=body.identifiers,
        limit=body.limit,
        download_path=download_path,
        relevance_gate=body.relevance_gate,
        literature_types=body.literature_types,
    )

    try:
        result = await asyncio.wait_for(
            service.acquire(acquisition_request),
            timeout=body.timeout_seconds,
        )
    except TimeoutError:
        logger.warning(
            "Standalone acquisition timed out after {}s: query={}",
            body.timeout_seconds,
            body.query,
        )
        raise HTTPException(
            status_code=504,
            detail=(
                f"Acquisition timed out after {body.timeout_seconds}s. "
                f"Files already downloaded remain under data/acquire/."
            ),
        ) from None
    except Exception as exc:
        logger.exception("Standalone acquisition failed: query={}", body.query)
        raise HTTPException(status_code=502, detail=f"Acquisition failed: {exc}") from exc

    downloads = [
        AcquireDownloadEntryResponse(
            file_path=entry.file_path,
            pdf_url=entry.pdf_url,
            resolved_url=entry.resolved_url,
            pre_parsed=entry.pre_parsed_markdown is not None,
        )
        for entry in result.downloads
    ]
    warnings = list(result.warnings or [])
    # The SDK's ``limit`` is a per-provider hint; cap the total number of
    # returned downloads so the response stays predictable. Downloaded files
    # beyond the cap remain on disk (content-addressed names) for later runs.
    if body.limit and len(downloads) > body.limit:
        warnings.append(f"DOWNLOADS_TRUNCATED: returning first {body.limit} of {len(downloads)} downloads")
        downloads = downloads[: body.limit]
    return AcquireResponse(
        success=result.success,
        error=result.error,
        warnings=warnings,
        downloads=downloads,
        items_count=len(result.items),
        elapsed_seconds=result.elapsed_time,
        audit=result.audit,
    )


@router.post("/run", response_model=PipelineRunResponse, status_code=202)
@limiter.limit("10/minute")
async def start_pipeline_run(
    request: Request,
    body: PipelineRunRequest,
    account: AuthContext = Depends(get_current_account),
):
    """Enqueue a new pipeline run job.

    Returns immediately with processing_run_id and status_url.
    The background dispatcher picks up queued jobs one at a time.
    """
    runner = get_pipeline_runner()
    jq = get_job_queue()
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None

    # Phase re-run: resume from existing state for target_phase 2/3/4
    if body.mode == "phase" and body.processing_run_id:
        return await _start_phase_rerun(
            body=body,
            account=account,
            owner_user_id=owner_user_id,
            runner=runner,
            job_queue=jq,
        )

    processing_run_id = str(uuid.uuid4())
    source_document_id = str(uuid.uuid4())

    # Decode base64 content and write to temp file if provided
    upload_file_path = await _store_upload(body, processing_run_id)

    online_action = "download" if body.source_type == "online" else None
    source_key = _build_source_key(body)

    # Build a temporary state for optional content-hash based cache/dedup.
    temp_state = _build_initial_state(
        body,
        processing_run_id=processing_run_id,
        source_document_id=source_document_id,
        owner_user_id=owner_user_id,
        source_key=source_key,
        upload_file_path=upload_file_path,
        online_action=online_action,
    )
    content_hash = None
    hash_required = runner.processing_cache_enabled or runner.duplicate_run_prevention_enabled
    if hash_required:
        content_hash = await runner.compute_initial_content_hash(temp_state)
    if content_hash:
        temp_state.content_hash = content_hash
        temp_state.source_key = _build_source_key(body, content_hash)
        source_key = temp_state.source_key
        cached_response = await _cached_run_response(runner, content_hash, owner_user_id)
        if cached_response is not None:
            _discard_upload(upload_file_path)
            return cached_response

    # N3: Duplicate run prevention
    if (
        runner.duplicate_run_prevention_enabled
        and source_key
        and await runner.is_running_for_source(source_key, owner_user_id=owner_user_id)
    ):
        _discard_upload(upload_file_path)
        raise HTTPException(
            status_code=409,
            detail=f"A pipeline run is already in progress for this source: {source_key}",
        )

    # Build request data for the job queue
    request_data = _build_queue_request_data(
        body,
        owner_user_id=owner_user_id,
        source_key=source_key,
        upload_file_path=upload_file_path,
        online_action=online_action,
    )

    if jq is not None:
        await jq.enqueue(
            job_id=uuid.uuid4(),
            processing_run_id=uuid.UUID(processing_run_id),
            source_document_id=uuid.UUID(source_document_id),
            owner_user_id=account.owner_user_id,
            request_data=request_data,
        )
    else:
        # Fallback: direct start when job queue is not configured
        await _start_without_queue(
            runner,
            temp_state,
            source_key=source_key,
            upload_file_path=upload_file_path,
        )

    return PipelineRunResponse(
        processing_run_id=processing_run_id,
        source_document_id=source_document_id,
        status="queued" if jq is not None else "accepted",
        status_url=f"/api/v1/pipeline/runs/{processing_run_id}/status",
    )


async def _start_phase_rerun(
    *,
    body: PipelineRunRequest,
    account: AuthContext,
    owner_user_id: str | None,
    runner: Any,
    job_queue: RunJobQueue | None,
) -> PipelineRunResponse:
    """Enqueue (or start) a re-run of phases 2-4 for an existing run."""
    existing_state = await runner.get_last_state(body.processing_run_id)
    if existing_state is None or existing_state.owner_user_id != owner_user_id:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {body.processing_run_id} not found",
        )
    if existing_state.pipeline_status in (PipelineStatus.PENDING, PipelineStatus.RUNNING):
        raise HTTPException(
            status_code=409,
            detail=f"Pipeline run {body.processing_run_id} is still active",
        )

    if job_queue is not None:
        await job_queue.enqueue(
            job_id=uuid.uuid4(),
            processing_run_id=uuid.UUID(existing_state.processing_run_id),
            source_document_id=uuid.UUID(existing_state.source_document_id),
            owner_user_id=account.owner_user_id,
            request_data={
                "mode": "phase",
                "source_type": body.source_type,
                "target_phase": body.target_phase,
                "processing_run_id_ref": body.processing_run_id,
                "owner_user_id": owner_user_id,
            },
        )
    else:
        await runner.start(_prepare_phase_rerun_state(existing_state, body.target_phase))

    return PipelineRunResponse(
        processing_run_id=existing_state.processing_run_id,
        source_document_id=existing_state.source_document_id,
        status="queued" if job_queue is not None else "accepted",
        status_url=f"/api/v1/pipeline/runs/{existing_state.processing_run_id}/status",
    )


async def _store_upload(body: PipelineRunRequest, processing_run_id: str) -> str | None:
    """Decode ``content_base64`` into a temp file, enforcing the size limit."""
    if not body.content_base64:
        return None
    max_size_mb = get_config().mineru.max_file_size_mb
    estimated_size = len(body.content_base64) * 3 // 4
    if estimated_size > max_size_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File too large. Maximum size: {max_size_mb}MB")
    try:
        content_bytes = base64.b64decode(body.content_base64, validate=True)
    except binascii.Error as exc:
        raise HTTPException(status_code=422, detail=f"Invalid base64 content: {exc}") from exc

    raw_fname = body.filename or f"{processing_run_id}.bin"
    fname = PurePosixPath(raw_fname.replace("\\", "/")).name
    _UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    upload_file_path = str(_UPLOAD_DIR / f"{processing_run_id}_{fname}")
    async with aiofiles.open(upload_file_path, "wb") as handle:
        await handle.write(content_bytes)
    return upload_file_path


def _discard_upload(upload_file_path: str | None) -> None:
    """Remove a temp upload that no run will consume."""
    if upload_file_path:
        Path(upload_file_path).unlink(missing_ok=True)


def _build_initial_state(
    body: PipelineRunRequest,
    *,
    processing_run_id: str,
    source_document_id: str,
    owner_user_id: str | None,
    source_key: str | None,
    upload_file_path: str | None,
    online_action: str | None,
) -> PipelineGraphState:
    """Build the state used for cache/dedup checks and a queue-less start."""
    return PipelineGraphState(
        processing_run_id=processing_run_id,
        source_document_id=source_document_id,
        owner_user_id=owner_user_id,
        mode=PipelineMode(body.mode),
        source_type=SourceType(body.source_type),
        target_phase=body.target_phase,
        source_key=source_key or None,
        upload_file_path=upload_file_path,
        pre_parsed_markdown=body.pre_parsed_markdown,
        query=body.query,
        identifiers=body.identifiers,
        action=online_action,
        relevance_gate=body.relevance_gate,
        literature_types=body.literature_types,
        created_at=datetime.now().isoformat(),
        extraction_target=body.extraction_target,
        extraction_profile=body.extraction_profile,
        extraction_mode=body.extraction_mode,
        ablation_disable_review=body.ablation_disable_review,
        ablation_disable_target_guard=body.ablation_disable_target_guard,
        ablation_disable_grounding=body.ablation_disable_grounding,
        ablation_original_only=body.ablation_original_only,
        review_reject_policy=body.review_reject_policy,
        extraction_track_mode=body.extraction_track_mode,
    )


def _build_queue_request_data(
    body: PipelineRunRequest,
    *,
    owner_user_id: str | None,
    source_key: str | None,
    upload_file_path: str | None,
    online_action: str | None,
) -> dict[str, Any]:
    """Build the job-queue payload for a new run."""
    request_data: dict[str, Any] = {
        "mode": body.mode,
        "source_type": body.source_type,
        "target_phase": body.target_phase,
        "owner_user_id": owner_user_id,
        "source_key": source_key,
        "upload_file_path": upload_file_path,
        "pre_parsed_markdown": body.pre_parsed_markdown,
        "query": body.query,
        "identifiers": body.identifiers,
        "action": online_action,
        "relevance_gate": body.relevance_gate,
        "literature_types": body.literature_types,
        "created_at": datetime.now().isoformat(),
        "extraction_mode": body.extraction_mode,
        "ablation_disable_review": body.ablation_disable_review,
        "ablation_disable_target_guard": body.ablation_disable_target_guard,
        "ablation_disable_grounding": body.ablation_disable_grounding,
        "ablation_original_only": body.ablation_original_only,
        "review_reject_policy": body.review_reject_policy,
        "extraction_track_mode": body.extraction_track_mode,
        "extraction_profile": body.extraction_profile,
    }
    if body.extraction_target is not None:
        request_data["extraction_target"] = body.extraction_target.model_dump()
    return request_data


async def _cached_run_response(
    runner: Any,
    content_hash: str,
    owner_user_id: str | None,
) -> PipelineRunResponse | None:
    """Return a completed cached run for *content_hash*, if caching is enabled."""
    if not runner.processing_cache_enabled:
        return None
    cached_state = await runner.check_processing_cache(content_hash, owner_user_id=owner_user_id)
    if cached_state is None or cached_state.pipeline_status != PipelineStatus.COMPLETED:
        return None
    logger.info(
        "Processing cache hit for content_hash={}, returning cached run={}",
        content_hash[:12],
        cached_state.processing_run_id,
    )
    return PipelineRunResponse(
        processing_run_id=cached_state.processing_run_id,
        source_document_id=cached_state.source_document_id,
        status="cached",
        status_url=f"/api/v1/pipeline/runs/{cached_state.processing_run_id}/status",
    )


async def _start_without_queue(
    runner: Any,
    initial_state: PipelineGraphState,
    *,
    source_key: str | None,
    upload_file_path: str | None,
) -> None:
    """Start a run directly when no job queue is configured."""
    from src.utils.exceptions import DuplicateRunError

    try:
        await runner.start(initial_state)
    except DuplicateRunError:
        _discard_upload(upload_file_path)
        raise HTTPException(
            status_code=409,
            detail=f"A pipeline run is already in progress for this source: {source_key}",
        )


@router.get("/runs", response_model=PipelineRunListResponse)
async def list_pipeline_runs(
    limit: int = 50,
    offset: int = 0,
    status: str | None = None,
    search: str | None = None,
    group_duplicates: bool = True,
    include_archived: bool = False,
    account: AuthContext = Depends(get_current_account),
):
    """List all pipeline runs as compact summaries (newest first).

    Args:
        status: Filter by pipeline_status (pending, running, completed, failed).
        search: Case-insensitive substring match on title / identifiers / source_key.
    """
    runner = get_pipeline_runner()
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None
    rows, total = await runner.list_runs(
        limit=limit,
        offset=offset,
        status=status,
        search=search,
        group_duplicates=group_duplicates,
        include_archived=include_archived,
        owner_user_id=owner_user_id,
    )

    items = []
    for row in rows:
        elapsed = _compute_elapsed(row.started_at, row.completed_at)
        items.append(
            PipelineRunSummaryResponse(
                processing_run_id=row.processing_run_id,
                pipeline_status=row.pipeline_status,
                title=row.title,
                started_at=row.started_at,
                completed_at=row.completed_at,
                elapsed_seconds=elapsed,
                current_phase=row.current_phase,
                completed_phases=row.completed_phases,
                total_phases=row.total_phases,
                duplicate_count=row.duplicate_count,
                error_phase=row.error_phase,
                archived_at=row.archived_at,
            )
        )

    return PipelineRunListResponse(items=items, total=total)


@router.get("/runs/{processing_run_id}/status", response_model=PipelineStatusResponse)
async def get_pipeline_status(
    processing_run_id: str,
    account: AuthContext = Depends(get_current_account),
):
    """Get the current status of a pipeline run.

    Checks job queue first (for queued/running jobs), then falls back to
    the in-memory cache and PostgreSQL for pipeline state details.
    """
    runner = get_pipeline_runner()
    jq = get_job_queue()
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None

    # Check job queue first — a queued job may not have pipeline state yet
    job_status: str | None = None
    if jq is not None:
        job_status = await jq.get_status(processing_run_id, owner_user_id=account.owner_user_id)
        if job_status == "queued":
            _empty_phases = PipelinePhasesResponse(
                acquisition=PhaseStatusResponse(status="pending"),
                parsing=PhaseStatusResponse(status="pending"),
                fact_chain=PhaseStatusResponse(status="pending"),
                standardization=PhaseStatusResponse(status="pending"),
            )
            return PipelineStatusResponse(
                processing_run_id=processing_run_id,
                source_document_id="",
                pipeline_status="queued",
                phases=_empty_phases,
            )

    state = await runner.get_last_state(processing_run_id)

    if state is None and job_status == "failed":
        # A queued job cancelled before the dispatcher created run state.
        _empty_phases = PipelinePhasesResponse(
            acquisition=PhaseStatusResponse(status="pending"),
            parsing=PhaseStatusResponse(status="pending"),
            fact_chain=PhaseStatusResponse(status="pending"),
            standardization=PhaseStatusResponse(status="pending"),
        )
        return PipelineStatusResponse(
            processing_run_id=processing_run_id,
            source_document_id="",
            pipeline_status="failed",
            phases=_empty_phases,
            error_message="Pipeline job ended before start",
        )

    if state is None or state.owner_user_id != owner_user_id:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {processing_run_id} not found",
        )

    phases = PipelinePhasesResponse(
        acquisition=_phase_detail_to_response(state.acquisition_status),
        parsing=_phase_detail_to_response(state.parsing_status),
        fact_chain=_phase_detail_to_response(state.fact_chain_status),
        standardization=_phase_detail_to_response(state.standardization_status),
    )

    elapsed = _compute_elapsed(state.started_at, state.completed_at)
    title = _state_title(state)

    return PipelineStatusResponse(
        processing_run_id=state.processing_run_id,
        source_document_id=state.source_document_id,
        pipeline_status=state.pipeline_status.value,
        current_phase=_determine_current_phase(state),
        skip_standardization_reason=state.skip_standardization_reason.value
        if state.skip_standardization_reason
        else None,
        phases=phases,
        error_message=state.error_message,
        error_phase=state.error_phase,
        started_at=state.started_at,
        completed_at=state.completed_at,
        elapsed_seconds=elapsed,
        title=title,
    )


@router.post("/runs/{processing_run_id}/archive", response_model=RunArchiveResponse)
async def archive_pipeline_run(
    processing_run_id: str,
    archived: bool = True,
    account: AuthContext = Depends(get_current_account),
):
    """Archive or restore a terminal pipeline run."""
    runner = get_pipeline_runner()
    state = await runner.get_last_state(processing_run_id)
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None
    if state is None or state.owner_user_id != owner_user_id:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {processing_run_id} not found",
        )
    if state.pipeline_status in (PipelineStatus.PENDING, PipelineStatus.RUNNING):
        raise HTTPException(
            status_code=409,
            detail=f"Pipeline run {processing_run_id} is still active",
        )
    state.archived_at = datetime.now().isoformat() if archived else None
    await runner.save_state(state)
    return RunArchiveResponse(
        processing_run_id=state.processing_run_id,
        archived=archived,
        archived_at=state.archived_at,
    )


@router.post("/runs/{processing_run_id}/cancel", response_model=RunCancelResponse)
async def cancel_pipeline_run(
    processing_run_id: str,
    account: AuthContext = Depends(get_current_account),
):
    """Cancel an active pipeline run.

    In-worker tasks are cancelled through the runner; queued jobs are marked
    failed in the shared queue. The run eventually reports ``failed`` with a
    cancellation message so the UI and audit trail see one terminal state.
    """
    runner = get_pipeline_runner()
    jq = get_job_queue()
    state = await runner.get_last_state(processing_run_id)
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None
    if state is None:
        if jq is not None:
            job_status = await jq.get_status(processing_run_id, owner_user_id=account.owner_user_id)
            if job_status in ("queued", "running"):
                await jq.cancel(processing_run_id, owner_user_id=account.owner_user_id)
                return RunCancelResponse(
                    processing_run_id=processing_run_id,
                    status="cancelled",
                    message="Queued job cancelled",
                )
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {processing_run_id} not found",
        )
    if state.owner_user_id != owner_user_id:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {processing_run_id} not found",
        )
    if state.pipeline_status not in (PipelineStatus.PENDING, PipelineStatus.RUNNING):
        raise HTTPException(
            status_code=409,
            detail=f"Pipeline run {processing_run_id} is not active",
        )

    cancelled_task = await runner.cancel_run(processing_run_id)
    cancelled_job = False
    if jq is not None:
        cancelled_job = await jq.cancel(
            processing_run_id,
            owner_user_id=account.owner_user_id,
        )
    if not cancelled_task and not cancelled_job:
        # Orphaned active row with no local task and no queue entry.
        state.pipeline_status = PipelineStatus.FAILED
        state.error_message = "Pipeline cancelled by user"
        state.completed_at = datetime.now(timezone.utc).isoformat()
        await runner.save_state(state)
        return RunCancelResponse(
            processing_run_id=processing_run_id,
            status="cancelled",
        )

    return RunCancelResponse(
        processing_run_id=processing_run_id,
        status="cancelling" if cancelled_task else "cancelled",
        message=None if cancelled_task else "Queued job cancelled",
    )


@router.get("/audit", response_model=PipelineAuditEventListResponse)
async def list_pipeline_audit_events(
    processing_run_id: str | None = None,
    source_document_id: str | None = None,
    limit: int = 200,
    account: AuthContext = Depends(get_current_account),
):
    """Return a derived pipeline/translation audit timeline.

    Filters:
        processing_run_id: one run's events.
        source_document_id: every run tied to one paper/document.
    """
    for value in (processing_run_id, source_document_id):
        if value is None:
            continue
        try:
            uuid.UUID(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid identifier: {value}") from exc

    bounded_limit = max(1, min(limit, 500))
    runner = get_pipeline_runner()
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None
    states = await runner.list_states_for_audit(
        limit=max(1, (bounded_limit + 5) // 6),
        processing_run_id=processing_run_id,
        source_document_id=source_document_id,
        owner_user_id=owner_user_id,
    )
    events: list[PipelineAuditEventResponse] = []
    for state in states:
        events.extend(_collect_pipeline_audit_events(state))
    events.sort(
        key=lambda event: event.completed_at or event.started_at or "",
        reverse=True,
    )
    events = events[:bounded_limit]
    return PipelineAuditEventListResponse(items=events, total=len(events))


@router.get("/runs/{processing_run_id}/observability", response_model=RunObservabilityResponse)
async def get_pipeline_observability(
    processing_run_id: str,
    account: AuthContext = Depends(get_current_account),
):
    """Return the unified run manifest: phases, models, artifacts, failures."""
    runner = get_pipeline_runner()
    state = await runner.get_last_state(processing_run_id)
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None
    if state is None or state.owner_user_id != owner_user_id:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {processing_run_id} not found",
        )

    phases = PipelinePhasesResponse(
        acquisition=_phase_detail_to_response(state.acquisition_status),
        parsing=_phase_detail_to_response(state.parsing_status),
        fact_chain=_phase_detail_to_response(state.fact_chain_status),
        standardization=_phase_detail_to_response(state.standardization_status),
    )
    artifacts, models, source_hash, prompt_versions = _collect_run_manifest(state)
    return RunObservabilityResponse(
        processing_run_id=state.processing_run_id,
        source_document_id=state.source_document_id,
        pipeline_status=state.pipeline_status.value,
        title=_state_title(state),
        source_key=state.source_key,
        source_hash=source_hash,
        started_at=state.started_at,
        completed_at=state.completed_at,
        elapsed_seconds=_compute_elapsed(state.started_at, state.completed_at),
        error_message=state.error_message,
        error_phase=state.error_phase,
        phases=phases,
        models=models,
        artifacts=artifacts,
        prompt_versions=prompt_versions,
        acquisition_audit=state.acquisition_audit,
    )


@router.get("/runs/{processing_run_id}/standardized-entities", response_model=StandardizedEntityListResponse)
async def get_standardized_entities(
    processing_run_id: str,
    account: AuthContext = Depends(get_current_account),
    store: EvidenceQueryStore = Depends(get_evidence_store),
):
    """Return distinct normalized entities bound to one run's evidence.

    Standardized entities are ordered first, followed by ambiguous and
    unmapped mentions, so the UI can render a complete Phase 4 detail list.
    """
    runner = get_pipeline_runner()
    state = await runner.get_last_state(processing_run_id)
    owner_user_id = str(account.owner_user_id) if account.owner_user_id else None
    if state is None or state.owner_user_id != owner_user_id:
        raise HTTPException(
            status_code=404,
            detail=f"Pipeline run {processing_run_id} not found",
        )

    result = await store.list_standardized_entities(processing_run_id=processing_run_id)
    return StandardizedEntityListResponse(
        items=[
            StandardizedEntityResponse(
                entity_id=item.entity_id,
                entity_type=item.entity_type,
                external_id=item.external_id,
                display_name=item.display_name,
                standardization_status=item.standardization_status,
                raw_texts=list(item.raw_texts),
                occurrence_count=item.occurrence_count,
            )
            for item in result.items
        ],
        total=len(result.items),
    )
