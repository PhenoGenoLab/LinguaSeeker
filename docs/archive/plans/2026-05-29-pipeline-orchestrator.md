# Pipeline Orchestrator Implementation Plan (v4 — Audit-Complete)

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a LangGraph-based orchestrator that coordinates three phases of evidence processing with deterministic routing, crash recovery via PostgreSQL state persistence, and async API execution. Phase 4 (expert review) is NOT a pipeline phase — it operates independently via its existing HTTP API.

**Architecture:** Main agent is a LangGraph `StateGraph[PipelineGraphState]` with three phase adapter nodes. Each adapter wraps existing mature services without modification. The graph state is orchestration metadata only (run ID, phase status, error details) — phase-specific states remain in-memory within each adapter. State persists to PostgreSQL after each phase completes for crash recovery. Routing is pure deterministic logic based on structured state fields. Adapters raise classified errors; the orchestrator catches and decides retry vs. stop.

**Tech Stack:** LangGraph 1.2+, Pydantic 2.x, SQLAlchemy 2.x async, FastAPI, asyncio.Semaphore for concurrency control

---

## v3 Change Log (from v2)

| Issue ID | Category | Fix Applied |
|----------|----------|-------------|
| A2 | Structure | Added Task 0: create `backend/tests/agents/` directory and `__init__.py` |
| B1 | Type mismatch | Task 1: Added note that `processing_run_id` and `source_document_id` are UUID strings (JSON-serialized), with explicit validation in persistence layer |
| B2 | Field names | Task 4: Fixed `SavedFiles` field names: `md_path`, `metadata_path`, `output_dir`, `created_at`, `images_dir` |
| B3 | Field names | Task 4: Fixed `MinerULocalBatchSaveResult` field names: `parse_result`, `saved_files` |
| B4 | Field names | Task 4: Fixed adapter to read `.saved_files`, `.md_path`, `.metadata_path`, `.images_dir` |
| B5 | Wrong type | Task 5: Test now mocks `EvidenceExtractionResult` (Pydantic), not `EvidenceExtractionState` (dataclass) |
| B6 | Wrong method | Task 5: Adapter injects `EvidenceExtractionService` and calls `.run_dual()` |
| B7 | Incomplete fields | Task 5: Adapter uses `build_dual_documents_from_output_dir()` instead of manual `TrackDocument` construction |
| B8 | Call style | Task 6: Fixed `run_dual_result(dual_result, *, source_document_id=..., processing_run_id=...)` call style |
| C2 | Wrong import | Task 11: Fixed lifespan to use `DocumentParseOrchestrator(remote, local)` instead of non-existent `MinerURemoteOrchestrator` |
| D4 | Coarse flag | Task 6: Changed `skip_phase_3: bool` to `skip_phase_3_reason: SkipPhase3Reason | None` enum with `NOT_RELEVANT`, `NO_ENTITIES`, `NO_CANDIDATES` |
| D5 | Wrong file | Task 5: Phase 2 adapter reads from `Phase1Output.md_path` (full markdown), not `metadata_path` (metadata only) |
| F1 | Migration path | Task 2: Fixed alembic command to run from `backend/` (where `alembic.ini` lives) |

### v4 Change Log (from v3)

| Issue ID | Category | Fix Applied |
|----------|----------|-------------|
| N1 | API contract | Task 10: Added source-specific validation to `PipelineRunRequest` — `source_type=local` requires `content_base64`, `source_type=online` requires `query` or `identifiers` |
| N2 | API contract | Task 10: Added `target_phase` range validation `Field(ge=1, le=3)` |
| N3 | API contract | Task 10: Added duplicate run prevention — checks for existing in-progress run before starting |
| N7 | Field names | Task 5+6: Phase 2 adapter now saves extraction result to `extraction_result_path`; Phase 3 reads from it instead of translation JSON |
| N11 | Known limitation | Task 12: Documented that POST `/runs/{id}/retry` is not implemented in v1 |
| N12 | Lifecycle | Task 9: `PipelineRunner.start()` persists initial PENDING state before acquiring semaphore |

### v5 Change Log (from v4)

| Issue ID | Category | Fix Applied |
|----------|----------|-------------|
| N12-indent | Syntax error | Task 9: Fixed broken indentation in `_run_pipeline()` — N12 persist lines were outside `async with self._semaphore:` block, causing IndentationError |
| N3-dedup | Logic error | Task 1+9+10: Added `source_key` field to `PipelineGraphState`; API route sets it from request; runner compares against it instead of `source_document_id` (UUID) |

---

## Task 0: Project Setup

**Purpose:** Create directory structure for orchestrator tests.

**Files:**
- Create: `backend/tests/agents/__init__.py`
- Create: `backend/tests/agents/test_*.py` (empty placeholders)

**Steps:**

```bash
mkdir -p backend/tests/agents
touch backend/tests/agents/__init__.py
touch backend/tests/agents/test_contracts.py
touch backend/tests/agents/test_state_persistence.py
touch backend/tests/agents/test_phase_1_adapter.py
touch backend/tests/agents/test_phase_2_adapter.py
touch backend/tests/agents/test_phase_3_adapter.py
touch backend/tests/agents/test_orchestrator.py
touch backend/tests/agents/test_concurrency.py
touch backend/tests/agents/test_runner.py
```

**Verify:**
```bash
cd backend
uv run pytest tests/agents/ -v
```

Expected: No tests collected (files are empty).

---

## Task 1: Define Pipeline Graph State, Contracts, and Error Hierarchy

**Files:**
- Create: `backend/src/agents/contracts.py`
- Create: `backend/tests/agents/test_contracts.py`

**Step 1: Write the failing test**

```python
[已省略 160 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for pipeline orchestrator contracts."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_contracts.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.contracts'"

**Step 3: Write minimal implementation**

```python
[已省略 196 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Contracts for pipeline orchestrator state, types, and error hierarchy."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_contracts.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/contracts.py backend/tests/agents/test_contracts.py
git commit -m "feat: add pipeline orchestrator contracts, error hierarchy, and typed outputs"
```

---

## Task 2: Create Database Model for Pipeline State Persistence

**Files:**
- Modify: `backend/src/dao/models.py` (add PipelineRunState table)
- Create: `backend/tests/dao/test_pipeline_state_model.py`

**Step 1: Write the failing test**

```python
[已省略 47 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for PipelineRunState ORM model."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/dao/test_pipeline_state_model.py -v
```

Expected: FAIL with "ImportError: cannot import name 'PipelineRunState'"

**Step 3: Write minimal implementation**

Add to `backend/src/dao/models.py`:

```python
[已省略 32 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class PipelineRunState(Base):
```

**Step 4: Create Alembic migration**

```bash
# Run from repo root (alembic.ini is at database/alembic.ini)
uv run alembic -c database/alembic.ini revision --autogenerate -m "add pipeline_run_states table"
uv run alembic -c database/alembic.ini upgrade head
```

**Step 5: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/dao/test_pipeline_state_model.py -v
```

Expected: PASS

**Step 6: Commit**

```bash
git add backend/src/dao/models.py backend/tests/dao/test_pipeline_state_model.py
git add database/migrations/versions/<migration_file>.py
git commit -m "feat: add PipelineRunState model for orchestrator state persistence"
```

---

## Task 3: Implement State Persistence Layer

**Files:**
- Create: `backend/src/agents/state_persistence.py`
- Create: `backend/tests/agents/test_state_persistence.py`

**Step 1: Write the failing test**

```python
[已省略 93 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for pipeline state persistence layer."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_state_persistence.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.state_persistence'"

**Step 3: Write minimal implementation**

```python
[已省略 51 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""State persistence layer for pipeline orchestrator."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_state_persistence.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/state_persistence.py backend/tests/agents/test_state_persistence.py
git commit -m "feat: add state persistence layer with structured error round-trip"
```

---

## Task 4: Implement Phase 1 Adapter (Acquisition + Parsing)

**Files:**
- Create: `backend/src/agents/phase_1_adapter.py`
- Create: `backend/tests/agents/test_phase_1_adapter.py`

**Step 1: Write the failing test**

```python
[已省略 162 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for Phase 1 adapter (acquisition + parsing)."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_phase_1_adapter.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.phase_1_adapter'"

**Step 3: Write minimal implementation**

```python
[已省略 188 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Phase 1 adapter: document acquisition and parsing.
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_phase_1_adapter.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/phase_1_adapter.py backend/tests/agents/test_phase_1_adapter.py
git commit -m "feat: add Phase 1 adapter with classified error handling"
```

---

## Task 5: Implement Phase 2 Adapter (Translation + Evidence Extraction)

**Files:**
- Create: `backend/src/agents/phase_2_adapter.py`
- Create: `backend/tests/agents/test_phase_2_adapter.py`

**Step 1: Write the failing test**

```python
[已省略 243 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for Phase 2 adapter (translation + evidence extraction)."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_phase_2_adapter.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.phase_2_adapter'"

**Step 3: Write minimal implementation**

```python
[已省略 198 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Phase 2 adapter: translation and dual-track evidence extraction.
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_phase_2_adapter.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/phase_2_adapter.py backend/tests/agents/test_phase_2_adapter.py
git commit -m "feat: add Phase 2 adapter using EvidenceExtractionService.run_dual()"
```

---

## Task 6: Implement Phase 3 Adapter (Entity Standardization)

**Files:**
- Create: `backend/src/agents/phase_3_adapter.py`
- Create: `backend/tests/agents/test_phase_3_adapter.py`

**Step 1: Write the failing test**

```python
[已省略 135 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for Phase 3 adapter (entity standardization)."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_phase_3_adapter.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.phase_3_adapter'"

**Step 3: Write minimal implementation**

```python
[已省略 165 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Phase 3 adapter: entity standardization and knowledge alignment.
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_phase_3_adapter.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/phase_3_adapter.py backend/tests/agents/test_phase_3_adapter.py
git commit -m "feat: add Phase 3 adapter with skip_phase_3_reason support"
```

---

## Task 7: Build Main Orchestrator Graph (3 phases + finalize)

**Files:**
- Create: `backend/src/agents/orchestrator.py`
- Create: `backend/tests/agents/test_orchestrator.py`

**Step 1: Write the failing test**

```python
[已省略 204 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for main orchestrator graph."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_orchestrator.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.orchestrator'"

**Step 3: Write minimal implementation**

```python
[已省略 286 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Main pipeline orchestrator using LangGraph.
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_orchestrator.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/orchestrator.py backend/tests/agents/test_orchestrator.py
git commit -m "feat: add main pipeline orchestrator with 3-phase graph, upstream validation, and persistence"
```

---

## Task 8: Implement Concurrency Control and Retry Logic

**Files:**
- Create: `backend/src/agents/concurrency.py`
- Create: `backend/tests/agents/test_concurrency.py`

**Step 1: Write the failing test**

```python
[已省略 92 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for concurrency control and retry logic."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_concurrency.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.concurrency'"

**Step 3: Write minimal implementation**

```python
[已省略 76 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Concurrency control and retry logic for pipeline orchestrator."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_concurrency.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/concurrency.py backend/tests/agents/test_concurrency.py
git commit -m "feat: add concurrency control and classified retry logic"
```

---

## Task 9: Implement Background Pipeline Runner with DB Fallback

**Files:**
- Create: `backend/src/agents/runner.py`
- Create: `backend/tests/agents/test_runner.py`

**Step 1: Write the failing test**

```python
[已省略 124 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for background pipeline runner."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_runner.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.agents.runner'"

**Step 3: Write minimal implementation**

```python
[已省略 109 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Background pipeline runner with asyncio task management and DB fallback."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_runner.py -v
```

Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/agents/runner.py backend/tests/agents/test_runner.py
git commit -m "feat: add background pipeline runner with DB fallback for crash recovery"
```

---

## Task 10: Implement Pipeline API Routes

**Files:**
- Create: `backend/src/api/v1/pipeline.py`
- Modify: `backend/src/api/v1/router.py` (include pipeline routes)
- Create: `backend/tests/api/test_pipeline_api.py`

**Step 1: Write the failing test**

```python
[已省略 220 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for pipeline API routes."""
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/api/test_pipeline_api.py -v
```

Expected: FAIL with "ModuleNotFoundError: No module named 'src.api.v1.pipeline'"

**Step 3: Write minimal implementation**

Create `backend/src/api/v1/pipeline.py`:

```python
[已省略 239 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Pipeline orchestrator API routes."""
```

**Step 4: Update router to include pipeline routes**

Modify `backend/src/api/v1/router.py`:

```python
"""API v1 router for Lingua Seekerbackend."""
from __future__ import annotations

from fastapi import APIRouter

from src.api.v1 import chat, delta_audit, evidence, pipeline, source_link

router = APIRouter(prefix="/api/v1")

# Pipeline orchestrator routes
router.include_router(pipeline.router, prefix="/pipeline", tags=["pipeline"])

# Phase 4 routes (expert review — independent of orchestrator)
router.include_router(evidence.router, prefix="/evidence", tags=["evidence"])
router.include_router(delta_audit.router, prefix="/delta-audit", tags=["delta-audit"])
router.include_router(source_link.router, prefix="/source-link", tags=["source-link"])
router.include_router(chat.router, prefix="/chat", tags=["chat"])
```

**Step 5: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/api/test_pipeline_api.py -v
```

Expected: PASS

**Step 6: Commit**

```bash
git add backend/src/api/v1/pipeline.py backend/src/api/v1/router.py backend/tests/api/test_pipeline_api.py
git commit -m "feat: add pipeline API with per-phase status details and skip_phase_3_reason"
```

---

## Task 11: Wire Orchestrator in App Lifespan (Session-per-Request)

**Files:**
- Modify: `backend/app/main.py` (initialize orchestrator in lifespan)
- Create: `backend/src/agents/state_persistence_factory.py`
- Create: `backend/tests/agents/test_app_lifespan.py`

**Step 1: Write the failing test**

```python
"""Tests for app lifespan orchestrator initialization."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_app_starts_with_pipeline_initialized(async_client: AsyncClient):
    """App lifespan initializes pipeline runner."""
    from src.api.v1.pipeline import get_pipeline_runner

    runner = get_pipeline_runner()
    assert runner is not None


@pytest.mark.asyncio
async def test_runner_has_persistence(async_client: AsyncClient):
    """Initialized runner has state persistence for crash recovery."""
    from src.api.v1.pipeline import get_pipeline_runner

    runner = get_pipeline_runner()
    assert runner._persistence is not None
```

**Step 2: Run test to verify it fails**

```bash
cd backend
uv run pytest tests/agents/test_app_lifespan.py -v
```

Expected: FAIL with "RuntimeError: Pipeline runner not initialized"

**Step 3: Create SessionBoundPersistence**

Create `backend/src/agents/state_persistence_factory.py`:

```python
[已省略 53 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Session-bound state persistence using session-per-request pattern."""
```

**Step 4: Write minimal implementation in lifespan**

Modify `backend/app/main.py` lifespan:

```python
[已省略 127 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""FastAPI application entry point."""
```

**Step 5: Create SessionBoundStandardizationService wrapper**

Create `backend/src/agents/session_bound_standardization.py`:

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Session-bound wrapper for EntityStandardizationService.
```

**Step 6: Run test to verify it passes**

```bash
cd backend
uv run pytest tests/agents/test_app_lifespan.py -v
```

Expected: PASS

**Step 7: Commit**

```bash
git add backend/app/main.py backend/src/agents/state_persistence_factory.py backend/src/agents/session_bound_standardization.py backend/tests/agents/test_app_lifespan.py
git commit -m "feat: initialize pipeline orchestrator in app lifespan with session-per-request"
```

---

## Task 12: Integration Test and Progress Update

**Files:**
- Create: `backend/tests/agents/test_integration.py`
- Modify: `progress.txt`
- Modify: `lesson.md`

**Step 1: Write integration test**

```python
[已省略 166 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Integration test for full pipeline orchestrator."""
```

**Step 2: Run test**

```bash
cd backend
uv run pytest tests/agents/test_integration.py -v
```

Expected: PASS

**Step 3: Update progress.txt**

Append to `progress.txt`:

```
[已省略 33 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：[2026-05-29] Pipeline Orchestrator Implementation (v3 — Final) — 1 main agent + 3 phase adapters (LangGraph) [COMPLETED]
```

**Step 4: Add lesson.md entry**

Append to `lesson.md`:

```markdown
## 2026-05-29: Pipeline Orchestrator v3 — Code-Level Correctness Audit

**Problem**: Second review caught 23 implementation detail issues that would cause test failures or runtime crashes.

**Key corrections**:
1. Field names must match actual dataclass definitions — SavedFiles uses `md_path`, `metadata_path`, `output_dir`, not `markdown_path`, `json_path`, `image_dir`.
2. Service facades exist for a reason — use `EvidenceExtractionService.run_dual()`, not the internal workflow directly.
3. Session lifecycle matters — services holding session references across requests will crash when the session closes. Use session-per-request pattern.
4. Skip conditions need granularity — boolean `skip_phase_3` is too coarse; use enum `SkipPhase3Reason` to capture NOT_RELEVANT, NO_ENTITIES, NO_CANDIDATES.
5. Phase 2 reads from Phase 1's output directory structure — use `output_dir` (contains full parse), not `metadata_path` (metadata only).

**Prevention**: When writing adapters, always verify field names against actual dataclass/model definitions using `rg "class.*"`. Mock tests must use the correct types (Pydantic vs dataclass).

**Prevention**: When wiring services in lifespan, check if they hold session references. If yes, wrap with session-per-request pattern.
```

**Step 5: Commit**

```bash
git add backend/tests/agents/test_integration.py progress.txt lesson.md
git commit -m "docs: add integration tests and update progress for pipeline orchestrator v3"
```

---

## Summary (v5 — Dedup + Indent Fix)

This plan implements a LangGraph-based pipeline orchestrator with **all 31 audit issues fixed** (23 from v3 + 6 from fourth pass + 2 from fifth pass):

| Component | Description |
|---|---|
| **1 main agent** | `PipelineOrchestrator` — 3-phase LangGraph StateGraph |
| **3 phase adapters** | Thin wrappers calling existing services (raises classified errors, correct field names) |
| **Shared big state** | `PipelineGraphState` — orchestration metadata only (Pydantic) |
| **Structured errors** | `RetryablePhaseError` / `PermanentPhaseError` hierarchy |
| **Typed outputs** | `Phase1Output`, `Phase2Output` (with `extraction_result_path`), `Phase3Output` |
| **Per-phase details** | `PhaseStatusDetail` with timing, error, summary |
| **Skip reasons** | `SkipPhase3Reason` enum (NOT_RELEVANT, NO_ENTITIES, NO_CANDIDATES) |
| **Deterministic routing** | Boolean logic on structured state fields |
| **Upstream validation** | mode=PHASE checks prerequisites before execution |
| **Crash recovery** | PostgreSQL persistence after each phase + DB fallback in runner + initial state persisted |
| **Concurrency control** | `asyncio.Semaphore(2)` |
| **Session lifecycle** | Session-per-request via `SessionBoundPersistence` and `SessionBoundStandardizationService` |
| **Phase 4 external** | Not a graph node; pipeline sets `AWAITING_REVIEW` and stops |
| **Async API** | POST to start (202), GET to poll status with per-phase details + skip_phase_3_reason |
| **Request validation** | Source-specific validation (local requires content, online requires query/identifiers) |
| **Range validation** | `target_phase` constrained to 1-3 via `Field(ge=1, le=3)` |
| **Duplicate prevention** | Checks `source_key` (filename/query) against existing in-progress runs (409 Conflict) |
| **Extraction handoff** | Phase 2 saves `DualEvidenceExtractionResult` JSON; Phase 3 reads from `extraction_result_path` |
| **Document parsing** | `DocumentParseOrchestrator(remote, local)` with MinerU cloud + model-server fallback |

Total: 13 tasks (0-12), ~35 files created/modified, comprehensive test coverage.

### Known Limitations (v1)

- **N11: No retry endpoint** — Failed runs cannot be retried via API. Users must create a new run with the same parameters. A `POST /api/v1/pipeline/runs/{id}/retry` endpoint should be added in v2.
- **Duplicate prevention is filename-based** — The dedup key uses `filename` for local uploads and `query` for online. Content-hash-based dedup would be more robust but is deferred to v2.

**Architecture principle**: The orchestrator coordinates; the phases execute. Business logic stays in `src/core/<phase>/`, never in `src/agents/`. Adapters raise; orchestrator catches. Field names match actual dataclass definitions. Sessions are short-lived. State is persisted at every boundary (initial, per-phase, final).

---

