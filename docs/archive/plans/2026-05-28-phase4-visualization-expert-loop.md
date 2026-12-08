# Phase 4: Evidence Visualization & Expert Feedback Loop Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement the P0 expert review and feedback loop for Phase 4, enabling clinical experts to review extracted evidence, provide corrections, and engage in AI-assisted dialogue.

**Architecture:** `visualize_evidence_with_expert_in_loop/` feature slice under `backend/src/core/`. Three new database tables (`review_audit_events`, `chat_sessions`, `chat_messages`) for audit and conversation persistence. Evidence cards have predefined schema; delta audit diffs on fixed field list. Review status state machine: `provisional → approved | corrected | rejected`. Chat service supports mixed mode: message persistence + AI replies using `REASONING_LLM_MODEL` with evidence context (~4000 tokens). Source linker provides single-track and cross-track bilingual traceability. No LangGraph review node; agents state extended for future review awareness.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, httpx, pytest-asyncio, uv, Ruff

---

**Status:** planned  
**Created:** 2026-05-28  
**Completed:** —  
**PR:** —

## Confirmed Decisions (from Q&A Q1-Q39)

**Scope:**
- Backend feature slice only (frontend deferred to separate sprint)
- P0 files: `feedback_service`, `delta_audit_service`, `source_linker`, `chat_service` (comment_service merged into chat)
- P1 deferred: `report_generator`, `knowledge_base_service`, `acmg_draft_service`

**Evidence Cards:**
- Predefined schema: `EvidenceCardPayload` with fixed field list
- Delta diff on: `gene, variant, phenotype, disease, classification, evidence_strength, evidence_type, functional_impact, inheritance_pattern, zygosity, references, summary`
- Arbitrary field paths rejected to prevent injection

**Review Status:**
- 3 states: `provisional → approved | corrected | rejected`, `corrected → approved`
- No `re_reviewed` state (audit trail tracks history)

**Target Types:**
- 3 implemented: `evidence_item`, `entity`, `missed_evidence`
- 7 declared but not implemented: `task, native_extraction, translated_extraction, translation, fusion, report, translation`

**Delta Audit:**
- Backend auto-compares old vs new (method A)
- Frontend sends PATCH with new values only
- `field_deltas` stored as JSONB array in `review_audit_events`
- Zero-noise: no delta record if old == new

**Chat Service:**
- Mixed mode: message persistence + AI replies
- AI context: current evidence card + entities + source span + other cards summary + conversation history (~4000 tokens)
- Model: `REASONING_LLM_MODEL` (cfg.llm_reasoning_*)
- Intent detection: pure question / correction instruction / note

**Source Linker:**
- 3 layers: single-track span → cross-track association → bilingual comparison
- Cross-track uses `canonical_evidence_id` as natural anchor (no extra alignment logic)

**Database:**
- 3 new tables: `review_audit_events`, `chat_sessions`, `chat_messages`
- Test DB required (separate from production `acmg_ps3`)

**Agents:**
- No `review_node` (human-in-the-loop, not auto-executed)
- Extend `GraphState` with `review_status_summary` and `active_review_run_id`
- No `pipeline_chat_orchestrator` in P0 (deferred to orchestrator build)

**Export:**
- P0: JSON API only (`GET /api/v1/tasks/{task_id}/result`)
- P1: CSV + PDF/DOCX with `report_generator`

---

## Prerequisites

- Read `docs/active/APP_FLOW.md` for Phase 4 user flows
- Read `docs/active/BACKEND_STRUCTURE.md` for target architecture
- Use @test-driven-development for each implementation task
- Use @systematic-debugging for any unexpected test failure
- Use @verification-before-completion before claiming completion
- Use @module-guide after module is implemented and tests pass
- Use @doc-organize after docs are updated
- Do not commit unrelated dirty worktree changes

---

## Phase A: Database Schema

### Task A1: Create review_audit_events migration

**Files:**
- Create: `database/migrations/versions/2026-05-28_add_review_and_chat_tables.py`
- Test: `backend/tests/dao/test_models.py`

**Step 1: Write failing ORM metadata tests**

Append to `backend/tests/dao/test_models.py`:

```python
[已省略 44 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_review_chat_tables_exist() -> None:
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/dao/test_models.py::test_review_chat_tables_exist -v`  
Expected: FAIL with "review_audit_events not in metadata.tables"

**Step 3: Create migration file**

Create `database/migrations/versions/2026-05-28_add_review_and_chat_tables.py`:

```python
[已省略 110 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""add review and chat tables for Phase 4
```

**Step 4: Add ORM models**

Append to `backend/src/dao/models.py`:

```python
[已省略 95 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class ReviewAuditEvent(Base):
```

**Step 5: Update EXPECTED_TABLES in test_models.py**

Modify `backend/tests/dao/test_models.py`:

```python
EXPECTED_TABLES = {
    "source_documents",
    "source_document_identifiers",
    "processing_runs",
    "normalized_entities",
    "entity_merge_events",
    "run_evidence_items",
    "evidence_entity_bindings",
    "canonical_evidence_items",
    "terminology_entries",
    "terminology_aliases",
    "terminology_relationships",
    "terminology_embeddings",
    "users",
    "review_audit_events",  # Phase 4
    "chat_sessions",        # Phase 4
    "chat_messages",        # Phase 4
}
```

**Step 6: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/dao/test_models.py -v`  
Expected: All tests PASS

**Step 7: Commit**

```bash
git add database/migrations/versions/2026-05-28_add_review_and_chat_tables.py
git add backend/src/dao/models.py
git add backend/tests/dao/test_models.py
git commit -m "feat: add Phase 4 review and chat database schema"
```

---

## Phase B: Core Contracts

### Task B1: Define EvidenceCardPayload and review enums

**Files:**
- Create: `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py`

**Step 1: Write failing contract tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py`:

```python
[已省略 106 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for Phase 4 contracts."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py::TestEvidenceCardPayload::test_minimal_payload -v`  
Expected: FAIL with "ModuleNotFoundError" or "ImportError"

**Step 3: Create contracts.py**

Create `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`:

```python
[已省略 168 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Typed contracts for Phase 4 evidence review and feedback."""
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py -v`  
Expected: All tests PASS

**Step 5: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py
git commit -m "feat: add Phase 4 core contracts and enums"
```

---

## Phase C: Feedback Service & Delta Audit

### Task C1: Implement DeltaAuditService

**Files:**
- Create: `backend/src/core/visualize_evidence_with_expert_in_loop/delta_audit_service.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_delta_audit.py`

**Step 1: Write failing tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_delta_audit.py`:

```python
[已省略 71 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for delta audit service."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_delta_audit.py::TestComputeDeltas::test_no_change_returns_empty -v`  
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Implement DeltaAuditService**

Create `backend/src/core/visualize_evidence_with_expert_in_loop/delta_audit_service.py`:

```python
[已省略 89 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Delta audit service for evidence review tracking."""
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_delta_audit.py -v`  
Expected: All tests PASS

**Step 5: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/delta_audit_service.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_delta_audit.py
git commit -m "feat: implement DeltaAuditService for field-level change tracking"
```

---

### Task C2: Implement FeedbackService

**Files:**
- Create: `backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_service.py`

**Step 1: Write failing tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_service.py`:

```python
[已省略 144 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for feedback service."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_feedback_service.py::TestFeedbackService::test_patch_single_field -v`  
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Implement FeedbackService**

Create `backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py`:

```python
[已省略 107 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Feedback service for evidence review and correction."""
```

**Step 4: Create db_session fixture**

Create `backend/tests/conftest.py`:

```python
[已省略 62 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Shared test fixtures.
```

**Step 5: Install aiosqlite for tests**

Run: `cd backend && uv add --dev aiosqlite`

**Step 6: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_feedback_service.py -v`  
Expected: All tests PASS

**Step 7: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_service.py
git add backend/tests/conftest.py
git add backend/pyproject.toml backend/uv.lock
git commit -m "feat: implement FeedbackService for evidence review and correction"
```

---

## Phase D: Source Linker

### Task D1: Implement SourceLinker for single-track traceability

**Files:**
- Create: `backend/src/core/visualize_evidence_with_expert_in_loop/source_linker.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_source_linker.py`

**Step 1: Write failing tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_source_linker.py`:

```python
[已省略 200 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for source linker service."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_source_linker.py::TestSourceLinker::test_get_single_track_span -v`  
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Implement SourceLinker**

Create `backend/src/core/visualize_evidence_with_expert_in_loop/source_linker.py`:

```python
[已省略 81 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Source linker for evidence traceability."""
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_source_linker.py -v`  
Expected: All tests PASS

**Step 5: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/source_linker.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_source_linker.py
git commit -m "feat: implement SourceLinker for evidence traceability"
```

---

## Phase E: Chat Service

### Task E1: Chat session and message persistence

**Files:**
- Create: `backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_service.py`

**Step 1: Write failing tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_service.py`:

```python
[已省略 133 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for chat service."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_chat_service.py::TestChatService::test_create_session -v`  
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Implement ChatService**

Create `backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py`:

```python
[已省略 142 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Chat service for evidence review conversations."""
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_chat_service.py -v`  
Expected: All tests PASS

**Step 5: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_service.py
git commit -m "feat: implement ChatService for session and message persistence"
```

---

### Task E2: AI reply generation with evidence context

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py`
- Create: `backend/src/core/visualize_evidence_with_expert_in_loop/providers.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_ai.py`

**Step 1: Write failing tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_ai.py`:

```python
[已省略 179 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for chat AI reply generation."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_chat_ai.py::TestChatAI::test_build_evidence_context -v`  
Expected: FAIL with "AttributeError: _build_evidence_context"

**Step 3: Create ReasoningLLMProvider**

Create `backend/src/core/visualize_evidence_with_expert_in_loop/providers.py`:

```python
[已省略 60 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""LLM provider wrappers for Phase 4 chat service."""
```

**Step 4: Extend ChatService with AI reply methods**

Append to `backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py`:

```python
[已省略 174 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：import re
```

**Step 5: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_chat_ai.py -v`  
Expected: All tests PASS

**Step 6: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/providers.py
git add backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_ai.py
git commit -m "feat: implement AI reply generation with evidence context"
```

---

### Task E3: SSE streaming for real-time AI replies

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py`
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/providers.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_sse.py`

**Step 1: Write failing tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_sse.py`:

```python
[已省略 114 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for chat SSE streaming."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_chat_sse.py::TestChatSSE::test_stream_reply_format -v`  
Expected: FAIL with "AttributeError: stream_reply"

**Step 3: Add stream method to ReasoningLLMProvider**

Append to `backend/src/core/visualize_evidence_with_expert_in_loop/providers.py`:

```python
[已省略 52 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class ReasoningLLMProvider:
```

Add import at top of `providers.py`:

```python
from collections.abc import AsyncIterator
import json
```

**Step 4: Add stream_reply method to ChatService**

Append to `backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py`:

```python
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from collections.abc import AsyncIterator
```

**Step 5: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_chat_sse.py -v`  
Expected: All tests PASS

**Step 6: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/providers.py
git add backend/src/core/visualize_evidence_with_expert_in_loop/chat_service.py
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_chat_sse.py
git commit -m "feat: implement SSE streaming for real-time AI replies"
```

---

## Phase F: Agents State Extension

### Task F1: Extend GraphState for review awareness

**Files:**
- Create: `backend/src/agents/__init__.py`
- Create: `backend/src/agents/state.py`

**Step 1: Create agents package**

Create `backend/src/agents/__init__.py`:

```python
"""Agent orchestration package."""
```

**Step 2: Create GraphState**

Create `backend/src/agents/state.py`:

```python
[已省略 28 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Global state for agent orchestration.
```

**Step 3: Verify import**

Run: `cd backend && uv run python -c "from src.agents.state import GraphState; print(GraphState.__annotations__)"`  
Expected: Prints `{'review_status_summary': dict[str, int], 'active_review_run_id': str | None}`

**Step 4: Commit**

```bash
git add backend/src/agents/__init__.py backend/src/agents/state.py
git commit -m "feat: add GraphState with Phase 4 review awareness fields"
```

---

## Phase G: API Router Mount

### Task G1: Mount Phase 4 routes in FastAPI app

**Files:**
- Modify: `backend/src/api/v1/router.py`
- Modify: `backend/app/main.py` (if needed)

**Step 1: Verify v1 router structure**

Check if `backend/src/api/v1/router.py` exists:

```bash
ls backend/src/api/v1/
```

If it doesn't exist, create the directory structure:

```bash
mkdir -p backend/src/api/v1
touch backend/src/api/v1/__init__.py
```

**Step 2: Create or update v1 router**

Create/update `backend/src/api/v1/router.py`:

```python
"""API v1 router for Lingua Seekerbackend."""
from __future__ import annotations

from fastapi import APIRouter

from src.api.v1 import chat, delta_audit, evidence, source_link

router = APIRouter(prefix="/api/v1")

# Phase 4 routes
router.include_router(evidence.router, prefix="/evidence", tags=["evidence"])
router.include_router(delta_audit.router, prefix="/delta-audit", tags=["delta-audit"])
router.include_router(source_link.router, prefix="/source-link", tags=["source-link"])
router.include_router(chat.router, prefix="/chat", tags=["chat"])
```

**Step 3: Create evidence routes**

Create `backend/src/api/v1/evidence.py`:

```python
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Evidence review and feedback routes."""
```

**Step 4: Create delta_audit routes**

Create `backend/src/api/v1/delta_audit.py`:

```python
[已省略 58 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Delta audit query routes."""
```

**Step 5: Create source_link routes**

Create `backend/src/api/v1/source_link.py`:

```python
[已省略 45 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Source linker routes for evidence traceability."""
```

**Step 6: Create chat routes**

Create `backend/src/api/v1/chat.py`:

```python
[已省略 146 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Chat routes for evidence review conversations."""
```

**Step 7: Create api/deps.py if not exists**

Check if `backend/src/api/deps.py` exists:

```bash
ls backend/src/api/deps.py
```

If not, create it:

```python
"""API dependencies."""
from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_config
from src.dao.connection import async_session_factory, build_async_engine

_engine = build_async_engine(get_config())
_session_factory = async_session_factory(_engine)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency: yield an async database session."""
    async with _session_factory() as session:
        yield session
```

**Step 8: Mount v1 router in main.py**

Modify `backend/app/main.py` to include the v1 router:

```python
from src.api.v1.router import router as v1_router

app.include_router(v1_router)
```

**Step 9: Verify routes are registered**

Run: `cd backend && uv run uvicorn app.main:app --reload --port 8000`

Check `/docs` to verify all Phase 4 endpoints are listed.

**Step 10: Commit**

```bash
git add backend/src/api/v1/
git add backend/src/agents/
git add backend/app/main.py
git commit -m "feat: mount Phase 4 API routes and extend GraphState"
```

---

## Phase H: Integration & Testing

### Task H1: Full integration verification

**Step 1: Run all tests**

```bash
cd backend
uv run pytest tests/ -v
```

Expected: All tests PASS (including new Phase 4 tests)

**Step 2: Verify Ruff linting**

```bash
cd backend
uv run ruff check .
```

Expected: No linting errors

**Step 3: Verify migration chain**

```bash
cd database
uv run alembic -c alembic.ini history
```

Expected: `review_chat_20260528` at head, chain intact from `init_mvp_schema`

**Step 4: Apply migrations to test database**

```bash
cd database
uv run alembic -c alembic.ini upgrade head
```

Expected: Migration completes without errors

**Step 5: Start backend server**

```bash
cd backend
uv run uvicorn app.main:app --reload --port 8000
```

Expected: Server starts on port 8000

**Step 6: Verify API documentation**

Open browser to `http://localhost:8000/docs` and verify:

- `/api/v1/evidence/{id}` PATCH endpoint
- `/api/v1/delta-audit/` GET endpoint
- `/api/v1/source-link/{id}/bilingual` GET endpoint
- `/api/v1/chat/sessions` POST/GET endpoints
- `/api/v1/chat/sessions/{id}/stream` GET endpoint (SSE)

**Step 7: Manual smoke test**

Using `curl` or Swagger UI:

1. Create a chat session:
   ```bash
   curl -X POST http://localhost:8000/api/v1/chat/sessions \
     -H "Content-Type: application/json" \
     -d '{"processing_run_id": "test-run-id"}'
   ```

2. Append a message:
   ```bash
   curl -X POST http://localhost:8000/api/v1/chat/sessions/{session_id}/messages \
     -H "Content-Type: application/json" \
     -d '{"role": "user", "content": "What is the gene?"}'
   ```

3. Verify AI reply is generated and appended

4. Test SSE streaming:
   ```bash
   curl -N http://localhost:8000/api/v1/chat/sessions/{session_id}/stream?user_message=What+is+the+gene?
   ```
   Expected: Stream of `data: {...}\n\n` events

**Step 8: Update progress.txt**

Append to `progress.txt`:

```
[2026-05-28] [phase4-visualization-expert-loop] [done] Implemented P0 features: feedback service with delta audit, source linker with bilingual traceability, chat service with AI replies and SSE streaming. 3 new tables (review_audit_events, chat_sessions, chat_messages), 5 service modules, full API route coverage.
```

**Step 9: Archive plan document**

```bash
mv docs/plans/2026-05-28-phase4-visualization-expert-loop.md docs/archive/plans/
```

**Step 10: Final commit**

```bash
git add progress.txt
git commit -m "docs: complete Phase 4 implementation and archive plan"
```

---

## Summary

This plan implements the Phase 4 P0 scope across 8 phases:

- **Phase A**: Database schema (3 new tables + migration)
- **Phase B**: Core contracts (Pydantic models, enums, validation)
- **Phase C**: Feedback + Delta Audit services (evidence patch + audit trail)
- **Phase D**: Source Linker (single-track + bilingual traceability)
- **Phase E**: Chat service (sessions, messages, AI replies, SSE streaming)
- **Phase F**: Agents state extension (GraphState for future review awareness)
- **Phase G**: API router mount (FastAPI routes for all services)
- **Phase H**: Integration testing (full suite, linting, migrations, smoke tests)

**Execution estimate**: ~3 days for a senior engineer following TDD discipline.

**Dependencies**:
- Phase A → B → C (feedback depends on contracts depends on schema)
- Phase D independent (can parallel with C)
- Phase E depends on B (contracts) and C (feedback service for corrections)
- Phase F independent
- Phase G depends on all service phases
- Phase H depends on everything

**P1 deferred modules** (not in this plan, tracked separately):
- `report_generator.py` — PDF/DOCX export; requires `weasyprint` + `python-docx` in `pyproject.toml` optional extras `[report]`
- `knowledge_base_service.py` — preset filters + full-text search (not NL-to-SQL)
- `acmg_draft_service.py` — rule-based ACMG classification + REASONING_LLM_MODEL for summary generation
- `dataset_builder.py` — active-learning dataset capture (write-only interface, no consumption logic)

**Test strategy** (aligned with Q24/Q25/Q39):
- Unit tests: in-memory SQLite via `db_session` fixture (fast, no external dependency)
- Integration tests: PostgreSQL test DB via `postgresql_db_session` fixture (requires `acmg_ps3_test` database)
- LLM tests: mock `ReasoningLLMProvider` in unit tests; `@pytest.mark.e2e` for real LLM (CI-excluded)
- Frontend: Vitest + React Testing Library (unit), MSW (integration), Playwright (E2E) — separate sprint

**Risk mitigation**:
- Use in-memory SQLite for unit tests (no DB dependency)
- Mock LLM provider in chat AI tests
- Real PostgreSQL integration tests in separate test DB
- Zero-noise delta audit (skip if old == new)
- Intent detection with regex (no LLM parsing overhead for simple patterns)
- SSE keepalive heartbeat prevents proxy timeouts (15s interval)
- `EvidenceCardPayload.DIFF_FIELDS` rejects arbitrary field paths to prevent injection
- Auth: no authentication in P0; `reviewer_id` defaults to `None` (or `default_user_id` when auth enabled)

---

