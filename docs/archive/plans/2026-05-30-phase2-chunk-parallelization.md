# Phase 2 Chunk-Level Parallelization — COMPLETED

> **Status:** ✅ All tasks implemented and tested (2026-05-30). Archive this document.

**Goal:** Parallelize LLM chunk calls within each evidence extraction stage to reduce Phase 2 processing time by ~70-80% (combined with the already-completed dual-track `run_dual()` parallelization).

**Architecture:** Bottom-up async conversion: provider → stages → workflow → api. Each LLM stage currently loops over document chunks sequentially; we convert to `asyncio.gather` so all chunks within a stage execute concurrently. The LangGraph workflow uses a **separate `_async_graph`** (async LLM nodes + sync compute nodes) alongside the original sync `_graph`, so `run()` and `run_async()` are both safe.

**Tech Stack:** Python asyncio, LangChain async API (`ainvoke`), LangGraph async (`ainvoke`), pytest-asyncio

**Concurrency control:** Each stage uses `asyncio.Semaphore(5)` to cap concurrent LLM calls. `asyncio.gather(return_exceptions=True)` ensures single-chunk failures are logged and skipped rather than aborting the stage.

**Test results:** 137 passed, 2 skipped across the extraction test suite.

---

### Task 0: Dual-Track Parallelization (ALREADY DONE)

**Status:** Completed. `run_dual()` in `extract_evidence/api.py:56-63` now uses `asyncio.gather` to run both tracks concurrently.

---

### Task 1: Async Provider — `invoke_structured()`

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/providers.py`
- Create: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_provider_async.py`

**Context:** `LangChainEvidenceProvider.invoke_structured()` is sync. It calls `structured.invoke()` and `llm.invoke()` (LangChain sync API). We need an async version that calls `ainvoke()` so it can be used with `asyncio.gather` in the stages. Keep the sync version for backward compatibility.

**Step 1: Write the failing test**

```python
[已省略 96 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_provider_async.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_provider_async.py -v
```

Expected: FAIL — `ainvoke_structured` does not exist.

**Step 3: Implement async methods in provider**

Add `ainvoke_structured`, `_ainvoke_json_text`, and `_arepair_json_with_llm` to `LangChainEvidenceProvider` in `providers.py`. These mirror the sync versions but use `ainvoke` instead of `invoke`:

```python
[已省略 88 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to LangChainEvidenceProvider class in providers.py
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_provider_async.py -v
```

Expected: PASS

**Step 5: Run existing tests to verify no regressions**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v --timeout=30
```

Expected: All existing tests PASS (sync methods unchanged).

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/providers.py \
        backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_provider_async.py
git commit -m "feat: add async ainvoke_structured to LangChainEvidenceProvider"
```

---

### Task 2: Async Stages — Chunk-Level Parallelization

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/evidence_map.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/catalog_extraction.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/special_evidence.py`
- Create: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages_async.py`

**Context:** Each stage has a `run()` method that loops `for chunk in chunks` and calls `self._provider.invoke_structured()` sequentially. We add `async run_async()` methods that use `asyncio.gather` on all chunk calls, and keep the sync `run()` for backward compatibility.

**Step 1: Write the failing test**

```python
[已省略 145 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages_async.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages_async.py -v
```

Expected: FAIL — `run_async` does not exist on stages.

**Step 3: Add `run_async()` to `RelevanceScanStage`** (`evidence_map.py`)

```python
[已省略 33 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to RelevanceScanStage class
```

Add `import asyncio` at the top of the file.

**Step 4: Add `run_async()` to `CatalogExtractionStage`** (`catalog_extraction.py`)

```python
[已省略 47 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to CatalogExtractionStage class
```

Add `import asyncio` at the top.

**Step 5: Add `run_async()` to `SpecialEvidenceStage`** (`special_evidence.py`)

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to SpecialEvidenceStage class
```

Add `import asyncio` at the top.

**Step 6: Run tests to verify they pass**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages_async.py -v
```

Expected: PASS

**Step 7: Run all existing extraction tests**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v --timeout=30
```

Expected: All PASS (sync `run()` methods unchanged).

**Step 8: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/evidence_map.py \
        backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/catalog_extraction.py \
        backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/special_evidence.py \
        backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages_async.py
git commit -m "feat: add async run_async to LLM stages with concurrent chunk processing"
```

---

### Task 3: Async Workflow — LangGraph `ainvoke`

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py` (or create new)

**Context:** `EvidenceExtractionWorkflow.run()` executes the LangGraph synchronously via `run_in_executor`. We add an async `run_async()` that calls `graph.ainvoke()` directly, so async nodes work natively without thread pool overhead. The graph nodes switch to calling the async stage methods.

**Step 1: Write the failing test**

```python
[已省略 68 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_async.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_async.py -v
```

Expected: FAIL — `run_async` does not exist.

**Step 3: Convert graph nodes to async and add `run_async()`**

In `workflow.py`, change all node methods to `async def` and call `run_async()` on stages. Then add a `run_async()` method that uses `graph.ainvoke()`:

```python
[已省略 31 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# In workflow.py — replace node methods and add run_async
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_async.py -v
```

Expected: PASS

**Step 5: Run existing workflow tests**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py -v --timeout=30
```

Expected: All PASS (sync `run()` still works).

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py \
        backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_async.py
git commit -m "feat: add async run_async to EvidenceExtractionWorkflow with ainvoke"
```

---

### Task 4: Wire Async Path — Service & Adapter

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/api.py:43-54`
- Modify: `backend/src/agents/phase_2_adapter.py:118`

**Context:** `EvidenceExtractionService.run()` calls `self._workflow.run()` (sync). We switch it to `run_async()` so the entire chain from adapter → service → workflow → stages → provider is async with concurrent chunk execution. The sync `run()` and `run_sync()` methods are preserved for backward compatibility.

**Step 1: Write the failing test**

```python
[已省略 62 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to existing test file or create:
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_service_async.py -v
```

Expected: FAIL — `run()` still calls `self._workflow.run()`, not `run_async()`.

**Step 3: Update `EvidenceExtractionService.run()` to use async workflow**

In `api.py`, change `run()` to call `run_async()`:

```python
async def run(self, document: TrackDocument) -> EvidenceExtractionResult:
    state = await self._workflow.run_async(document)  # was: self._workflow.run(document)
    return EvidenceExtractionResult(
        status=state.status,
        document_id=document.document_id,
        track=document.track,
        evidence_map=state.evidence_map,
        evidence_items=state.evidence_items,
        evidence_chains=state.evidence_chains,
        special_evidence=state.special_evidence,
        quality_report=state.quality_report,
    )
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_service_async.py -v
```

Expected: PASS

**Step 5: Verify `phase_2_adapter.py` needs no changes**

`Phase2Adapter.run()` at line 118 already calls `await self._extraction.run_dual(dual_documents)`, which calls `await self.run(...)`, which now calls `run_async()`. No adapter changes needed — the async path propagates automatically.

**Step 6: Run full test suite**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v --timeout=30
```

Expected: All PASS.

**Step 7: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/api.py \
        backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_service_async.py
git commit -m "feat: wire service.run() to async workflow path"
```

---

### Task 5: Lint & Cleanup

**Files:**
- All modified files from Tasks 1-4

**Step 1: Run Ruff**

```bash
cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/extract_evidence/
```

Fix any lint errors.

**Step 2: Run full test suite one final time**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v --timeout=30
```

Expected: All PASS.

**Step 3: Final commit (if cleanup needed)**

```bash
git add -u
git commit -m "chore: lint cleanup for async parallelization changes"
```

---

## Summary

| Task | What | Files Changed | Expected Speedup |
|---|---|---|---|
| 0 (done) | Dual-track parallelization | `api.py` | ~35% on Phase 2 |
| 1 | Async provider (`ainvoke_structured`) | `providers.py` | Foundation for Tasks 2-4 |
| 2 | Async stages (`run_async` + `asyncio.gather`) | 3 stage files | ~67% per chunk count |
| 3 | Async workflow (`run_async` + `ainvoke`) | `workflow.py` | Removes thread pool overhead |
| 4 | Wire service to async path | `api.py` | End-to-end async |
| 5 | Lint & cleanup | — | — |

**Combined effect:** Phase 2 processing time reduced by ~70-80%. For a document producing 5 chunks per stage, the LLM time per track drops from 5×T to ~1×T (all chunks concurrent). With both tracks also concurrent, total LLM time ≈ max(track1, track2) ≈ 1×T instead of 10×T.

**Risk mitigation:** All sync methods (`run()`, `run_sync()`, `run_dual_sync()`) are preserved. The async path is additive, not replacing. If async has issues, fall back to sync by changing one line in `api.py`.
