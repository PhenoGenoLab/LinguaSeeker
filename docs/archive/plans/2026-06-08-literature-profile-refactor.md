# Literature Profile Read Model Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a `literature_profiles` table as a document-level aggregated read model, so the frontend queries one row per literature article instead of pivoting dozens of field-level `canonical_evidence_items` rows in memory.

**Architecture:** CQRS read-model pattern. The existing `canonical_evidence_items` table remains the write-side source of truth (field-level, versioned, immutable per run). A new `literature_profiles` table aggregates evidence by `source_document_id` into structured JSONB (`evidence_groups`), providing the frontend with a single-row-per-article query surface. The profile is refreshed synchronously after Phase 3 standardization and after Phase 4 feedback patches.

**Tech Stack:** SQLAlchemy ORM (async), Alembic migration, Pydantic contracts, FastAPI routes, pytest.

---

## Current Problem

The `canonical_evidence_items` table stores evidence at field granularity: one article with 50 ACMG fields produces ~100 rows (50 fields x 2 tracks). The `SearchService.search_evidence()` method must:

1. Query all field-level rows matching filters
2. Group them by `group_id` in Python
3. Pivot gene/variant/disease/classification from individual rows
4. Batch-load `source_document_identifiers` for PMID/DOI
5. Apply pagination in memory

This is slow, error-prone, and forces the frontend to assemble per-article views from scattered field-level data.

## Target State

A new `literature_profiles` table stores one row per `source_document_id`. Each row contains:

- Denormalized metadata (pmid, doi, title, authors, journal, year)
- Aggregated `evidence_groups` JSONB (all evidence chains with their fields)
- Document-level review status and confidence
- Pipeline run statistics

The frontend queries `literature_profiles` directly — one SQL query, one row per article, no in-memory pivoting.

---

## Task 1: Database Migration — Create `literature_profiles` Table

**Files:**
- Create: `database/migrations/versions/2026-06-08_add_literature_profiles.py`
- Read: `database/migrations/versions/2026-06-08_add_performance_indexes.py` (for migration style reference)

**Step 1: Write the migration file**

```python
[已省略 76 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Add literature_profiles aggregated read model.
```

**Step 2: Verify migration syntax**

Run: `cd backend && uv run alembic check`
Expected: No syntax errors.

**Step 3: Commit**

```bash
git add database/migrations/versions/2026-06-08_add_literature_profiles.py
git commit -m "feat(db): add literature_profiles aggregated read model table"
```

---

## Task 2: ORM Model — Add `LiteratureProfile` to models.py

**Files:**
- Modify: `backend/src/dao/postgresql/models.py` (add after `SourceDocumentIdentifier` class)
- Test: `backend/tests/dao/postgresql/test_literature_profile_model.py`

**Step 1: Write the failing test**

Create `backend/tests/dao/postgresql/test_literature_profile_model.py`:

```python
[已省略 59 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for LiteratureProfile ORM model."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/dao/postgresql/test_literature_profile_model.py -v`
Expected: FAIL — `ImportError: cannot import name 'LiteratureProfile'`

**Step 3: Add the ORM model**

Add to `backend/src/dao/postgresql/models.py` after `SourceDocumentIdentifier` (around line 84):

```python
[已省略 70 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class LiteratureProfile(Base):
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/dao/postgresql/test_literature_profile_model.py -v`
Expected: PASS (3 tests)

**Step 5: Commit**

```bash
git add backend/src/dao/postgresql/models.py backend/tests/dao/postgresql/test_literature_profile_model.py
git commit -m "feat(db): add LiteratureProfile ORM model"
```

---

## Task 3: Literature Profile Repository — Refresh Logic

**Files:**
- Create: `backend/src/dao/postgresql/literature_profile_repo.py`
- Test: `backend/tests/dao/postgresql/test_literature_profile_repo.py`

The refresh logic aggregates all `canonical_evidence_items` for a given `source_document_id` into the `evidence_groups` JSONB structure. It also denormalizes metadata from `source_document_identifiers` and `source_documents.raw_metadata`.

**Step 1: Write the failing tests**

Create `backend/tests/dao/postgresql/test_literature_profile_repo.py`:

```python
[已省略 134 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for LiteratureProfileRepository."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/dao/postgresql/test_literature_profile_repo.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Implement the repository**

Create `backend/src/dao/postgresql/literature_profile_repo.py`:

```python
[已省略 420 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Literature profile repository for document-level aggregated read model.
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/dao/postgresql/test_literature_profile_repo.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/dao/postgresql/literature_profile_repo.py backend/tests/dao/postgresql/test_literature_profile_repo.py
git commit -m "feat(db): add LiteratureProfileRepository with refresh and search"
```

---

## Task 4: Pipeline Integration — Trigger Profile Refresh After Phase 3

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/core.py` (add refresh call after `upsert_canonical_evidence`)
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/repositories.py` (add `refresh_literature_profile` method)
- Test: `backend/tests/core/standardize_entities_and_align_knowledge/test_literature_profile_refresh.py`

**Step 1: Write the failing test**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_literature_profile_refresh.py`:

```python
[已省略 54 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for literature profile refresh after standardization."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_literature_profile_refresh.py -v`
Expected: FAIL — `refresh_literature_profile` not called (AttributeError or assertion failure)

**Step 3: Add refresh method to StandardizationRepository**

Add to `backend/src/core/standardize_entities_and_align_knowledge/repositories.py` at the end of the `StandardizationRepository` class:

```python
async def refresh_literature_profile(self, source_document_id: UUID) -> None:
    """Refresh the literature_profiles read model for a document."""
    from src.dao.postgresql.literature_profile_repo import LiteratureProfileRepository

    profile_repo = LiteratureProfileRepository(self._session)
    await profile_repo.refresh_for_document(source_document_id)
```

**Step 4: Add refresh call to StandardizationService.run()**

Modify `backend/src/core/standardize_entities_and_align_knowledge/core.py` — add after the `upsert_canonical_evidence` call (line 39):

```python
        await self._repository.upsert_canonical_evidence(input_data, matches, entity_ids)
        await self._repository.refresh_literature_profile(input_data.source_document_id)
```

**Step 5: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_literature_profile_refresh.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/core.py backend/src/core/standardize_entities_and_align_knowledge/repositories.py backend/tests/core/standardize_entities_and_align_knowledge/test_literature_profile_refresh.py
git commit -m "feat(pipeline): trigger literature profile refresh after Phase 3 standardization"
```

---

## Task 5: Feedback Integration — Refresh Profile After Phase 4 Patch

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py` (add refresh call after patch)
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_profile_refresh.py`

**Step 1: Write the failing test**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_profile_refresh.py`:

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for literature profile refresh after feedback patch."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_feedback_profile_refresh.py -v`
Expected: FAIL — `_refresh_literature_profile` not found

**Step 3: Add refresh method to FeedbackService**

Add to `backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py`:

```python
async def _refresh_literature_profile(self, source_document_id: UUID) -> None:
    """Refresh the literature profile after evidence patch."""
    from src.dao.postgresql.literature_profile_repo import LiteratureProfileRepository

    profile_repo = LiteratureProfileRepository(self._session)
    await profile_repo.refresh_for_document(source_document_id)
```

**Step 4: Call refresh at the end of patch_evidence()**

Modify the `patch_evidence()` method to call `_refresh_literature_profile` after the commit. Add before the return statement:

```python
        # Refresh literature profile after patch
        await self._refresh_literature_profile(evidence.source_document_id)
```

**Step 5: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_feedback_profile_refresh.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_profile_refresh.py
git commit -m "feat(feedback): refresh literature profile after evidence patch"
```

---

## Task 6: API Routes — Add Literature Profile Endpoints

**Files:**
- Modify: `backend/src/api/v1/evidence.py` (add new routes)
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py` (add response models)
- Test: `backend/tests/api/test_literature_profile_api.py`

**Step 1: Write the failing tests**

Create `backend/tests/api/test_literature_profile_api.py`:

```python
[已省略 87 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for literature profile API endpoints."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/api/test_literature_profile_api.py -v`
Expected: FAIL — `ImportError` or `AttributeError`

**Step 3: Add response contracts**

Add to `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`:

```python
[已省略 73 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class LiteratureProfileSummary(BaseModel):
```

**Step 4: Add API routes**

Add to `backend/src/api/v1/evidence.py`:

```python
[已省略 71 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@router.get("/literature/search", response_model=LiteratureSearchResponse)
```

Also add the required imports at the top of `evidence.py`:
```python
from src.core.visualize_evidence_with_expert_in_loop.contracts import (
    EvidenceGroupDetailResponse,
    EvidencePatchRequest,
    EvidenceSearchResponse,
    LiteratureProfileDetailResponse,
    LiteratureSearchResponse,
    LiteratureProfileSummary,
    PatchResultResponse,
)
```

**Step 5: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/api/test_literature_profile_api.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add backend/src/api/v1/evidence.py backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py backend/tests/api/test_literature_profile_api.py
git commit -m "feat(api): add literature profile search and detail endpoints"
```

---

## Task 7: Admin Refresh Endpoint — Bulk Rebuild

**Files:**
- Modify: `backend/src/api/v1/evidence.py` (add admin refresh route)

**Step 1: Add bulk refresh endpoint**

Add to `backend/src/api/v1/evidence.py`:

```python
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@router.post("/literature/refresh")
```

**Step 2: Commit**

```bash
git add backend/src/api/v1/evidence.py
git commit -m "feat(api): add admin endpoint for bulk literature profile refresh"
```

---

## Task 8: End-to-End Integration Test

**Files:**
- Create: `backend/tests/integration/test_literature_profile_e2e.py`

**Step 1: Write the integration test**

```python
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""End-to-end integration test for literature profile lifecycle.
```

**Step 2: Commit**

```bash
git add backend/tests/integration/test_literature_profile_e2e.py
git commit -m "test: add integration test for literature profile lifecycle"
```

---

## Task 9: Update progress.txt and lesson.md

**Step 1: Update progress.txt**

Append:
```
[2026-06-08] [Add literature_profiles aggregated read model] [In Progress]
```

**Step 2: Commit**

```bash
git add progress.txt
git commit -m "docs: record literature profile refactoring progress"
```

---

## File Change Summary

| Action | File | Purpose |
|--------|------|---------|
| Create | `database/migrations/versions/2026-06-08_add_literature_profiles.py` | Alembic migration |
| Modify | `backend/src/dao/postgresql/models.py` | Add `LiteratureProfile` ORM model |
| Create | `backend/src/dao/postgresql/literature_profile_repo.py` | Repository with refresh + search |
| Modify | `backend/src/core/standardize_entities_and_align_knowledge/core.py` | Trigger profile refresh in Phase 3 |
| Modify | `backend/src/core/standardize_entities_and_align_knowledge/repositories.py` | Add `refresh_literature_profile()` |
| Modify | `backend/src/core/visualize_evidence_with_expert_in_loop/feedback_service.py` | Trigger profile refresh after Phase 4 patch |
| Modify | `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py` | Add `LiteratureProfileSummary`, `LiteratureSearchResponse`, `LiteratureProfileDetailResponse` |
| Modify | `backend/src/api/v1/evidence.py` | Add `/literature/search`, `/literature/{id}/detail`, `/literature/refresh` routes |
| Create | `backend/tests/dao/postgresql/test_literature_profile_model.py` | ORM model tests |
| Create | `backend/tests/dao/postgresql/test_literature_profile_repo.py` | Repository tests |
| Create | `backend/tests/core/standardize_entities_and_align_knowledge/test_literature_profile_refresh.py` | Phase 3 integration test |
| Create | `backend/tests/core/visualize_evidence_with_expert_in_loop/test_feedback_profile_refresh.py` | Phase 4 integration test |
| Create | `backend/tests/api/test_literature_profile_api.py` | API endpoint tests |
| Create | `backend/tests/integration/test_literature_profile_e2e.py` | E2E integration test |

## Design Decisions

1. **Synchronous refresh** — Profile refresh happens inline after Phase 3 and Phase 4. This keeps the architecture simple. If latency becomes an issue, move to a background task queue.

2. **JSONB evidence_groups** — Evidence fields are aggregated into a JSONB array rather than a separate normalized table. This allows single-row reads for the frontend and avoids N+1 queries. The trade-off is that field-level queries within a profile require JSONB operators.

3. **ON CONFLICT upsert** — Uses PostgreSQL's `ON CONFLICT DO UPDATE` for atomic upserts, avoiding race conditions when multiple runs process the same document concurrently.

4. **Backward compatibility** — Existing `/evidence/search`, `/evidence/groups/detail`, and `/evidence/{id}` endpoints remain unchanged. The new `/literature/*` endpoints are additive. Frontend can migrate incrementally.

5. **Review status aggregation** — Document-level review_status uses worst-case semantics: if any evidence item is "rejected", the document is "rejected". This provides conservative visibility for reviewers.
