# Extract Evidence Long Document Chunking Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add token-budgeted chunking to evidence extraction so long biomedical papers are scanned and extracted without overflowing the LLM context window.

**Architecture:** Keep the change inside the existing `extract_evidence/` vertical slice. Add extraction-local chunk contracts and helpers that reuse the existing token estimator/segmenter from the translation module, then update LLM stages to fan out over chunks and deterministically merge typed results before the existing grouping, grounding, chain assembly, and quality gate stages run. The orchestrator remains topology-only; relevance, catalog, and special-evidence business behavior stay in feature stages and pure helper functions.

**Tech Stack:** Python 3.12, Pydantic, dataclasses, LangGraph, loguru, pytest, uv, Ruff

---

**Status:** planned
**Created:** 2026-05-26
**Completed:** —
**PR:** —

## Context

Current translation code already has robust segmentation in `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/format/segmenter.py`:

- `estimate_tokens(text)`: ASCII chars / 4 plus non-ASCII chars.
- `segment_text(text, max_tokens, prompt_overhead_tokens)`: paragraph-first, sentence-second, hard-split fallback.

Current extraction code still sends whole documents into LLM prompts:

- `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/evidence_map.py:13-25`
- `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/catalog_extraction.py:16-35`
- `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/special_evidence.py:18-39`
- `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py:50-65`

`.old_version/` was checked for reusable extraction chunking logic. No reusable evidence-extraction chunking implementation exists; only unrelated Qdrant embedding chunking was found. Reuse the current translation segmenter instead of copying legacy code.

## Decisions

- Use an extraction-local helper module: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`.
- Reuse `estimate_tokens` and `segment_text`; do not introduce a tokenizer dependency.
- Default extraction input budget is `16_000` tokens, matching translation's conservative input budget.
- Do not add env/config knobs in this change. Keep the budget as an internal constant and constructor override for tests.
- Preserve global `ContentBlock` indices in every block prompt chunk. `source.block_index` must still refer to the original `TrackDocument.blocks[]` index.
- For documents without blocks, chunk `TrackDocument.formatted_text` and let existing text-based grounding fallback continue to work.
- Merge relevance maps by OR-ing `relevant` and stable-deduping term/reference arrays.
- Merge catalog items as sparse extraction output; do not backfill full catalogs inside `CatalogExtractionStage`.
- Chunk `SpecialEvidenceStage` too. It is not called out in the initial risk summary, but it currently uses `build_block_prompt_text(document)` and has the same long-document context risk.
- Keep provider APIs unchanged. Only stage internals and optional constructor test hooks change.

## Success Criteria

- Long documents produce multiple LLM calls instead of one oversized prompt for relevance scan, catalog extraction, and special evidence.
- Each LLM prompt stays within the configured input budget according to `estimate_tokens`.
- Catalog prompts preserve original block indices across chunks.
- Aggregated relevance maps and evidence items remain typed Pydantic/dataclass contracts; no bare `dict` return contracts are introduced.
- Existing source grounding, group assignment, chain assembly, and quality gate behavior continue to run without workflow topology changes.

## Task 1: Add Extraction Chunk Contracts And Helpers

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`
- Create: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`

**Step 1: Write the failing tests**

Create `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`:

```python
[已省略 65 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.chunking import (
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py -v
```

Expected: FAIL with `ModuleNotFoundError` for `extract_evidence.chunking`.

**Step 3: Add the minimal implementation**

Create `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`:

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Token-budgeted prompt chunking helpers for evidence extraction."""
```

**Step 4: Fix import path if needed**

If the relative import fails, use the absolute import:

```python
from src.core.cross_lingual_process_and_extract_evidence.cross_lingual.format.segmenter import segment_text
```

Do not copy `segment_text`.

**Step 5: Run test to verify it passes**

Run:

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py
git commit -m "feat: add evidence extraction prompt chunking helpers"
```

## Task 2: Add Block Prompt Chunking While Preserving Global Block Indices

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`

**Step 1: Write failing prompt and chunk tests**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py`:

```python
def test_build_block_prompt_text_can_select_original_block_indices():
    doc = TrackDocument(
        document_id="doc-1",
        track=Track.ORIGINAL,
        formatted_text="",
        page_spans=[],
        blocks=[
            ContentBlock(type="text", page_idx=0, text="Title"),
            ContentBlock(type="text", page_idx=1, text="BRCA1 c.5266dupC"),
            ContentBlock(type="table", page_idx=2, table_body="GLA c.1000G>A"),
        ],
    )

    text = build_block_prompt_text(doc, block_indices=(1, 2))

    assert "[Block 0" not in text
    assert "[Block 1 | text | page 2]" in text
    assert "[Block 2 | table | page 3]" in text
```

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`:

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.chunking import (
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py::test_build_block_prompt_text_can_select_original_block_indices \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py::test_block_prompt_chunks_preserve_original_indices \
  -v
```

Expected: FAIL because `build_block_prompt_text()` does not accept `block_indices` and `build_block_prompt_chunks()` does not exist.

**Step 3: Refactor prompt formatting minimally**

In `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py`, add `Sequence` under `TYPE_CHECKING` imports or directly import it:

```python
from collections.abc import Sequence
```

Replace `build_block_prompt_text()` with:

```python
[已省略 29 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def format_block_prompt_entry(index: int, block: ContentBlock, body: str | None = None) -> str:
```

Keep existing `block_readable_text()`, `block_context_ref()`, and `map_block_type()` behavior unchanged.

**Step 4: Add block chunking helper**

In `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`, add imports:

```python
from .contracts import ContentBlock, TrackDocument
from .prompts import block_readable_text, format_block_prompt_entry
from ..cross_lingual.format.segmenter import estimate_tokens
```

Then add:

```python
[已省略 60 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def build_block_prompt_chunks(
```

**Step 5: Run tests**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py \
  -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py \
  backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py
git commit -m "feat: chunk evidence prompts by document blocks"
```

## Task 3: Chunk Relevance Scan And Merge Evidence Maps

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/evidence_map.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py`

**Step 1: Write the failing stage test**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py`:

```python
[已省略 28 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_evidence_map_stage_chunks_long_document_and_merges_maps():
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_evidence_map_stage_chunks_long_document_and_merges_maps \
  -v
```

Expected: FAIL because `RelevanceScanStage.__init__()` does not accept `input_budget_tokens` and calls provider once.

**Step 3: Implement relevance chunking**

Modify `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/evidence_map.py`:

```python
[已省略 47 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Evidence map stage — relevance scan and structure discovery."""
```

If relative import `from ...cross_lingual` is wrong, use the existing absolute package import for `estimate_tokens`.

**Step 4: Run targeted tests**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_evidence_map_stage_calls_fast_tier \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_evidence_map_stage_chunks_long_document_and_merges_maps \
  -v
```

Expected: PASS. Existing single-chunk test should still see one call and `stage="relevance_scan"`.

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/evidence_map.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py
git commit -m "feat: chunk relevance scans for long documents"
```

## Task 4: Chunk Catalog Extraction And Merge Sparse Items

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/catalog_extraction.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py`

**Step 1: Write failing merge helper test**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`:

```python
[已省略 38 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.chunking import merge_sparse_evidence_items
```

**Step 2: Write failing catalog stage test**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py`:

```python
[已省略 65 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_catalog_extraction_stage_chunks_block_prompts_and_keeps_global_block_indices():
```

**Step 3: Run tests to verify they fail**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py::test_merge_sparse_evidence_items_keeps_best_duplicate \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_catalog_extraction_stage_chunks_block_prompts_and_keeps_global_block_indices \
  -v
```

Expected: FAIL because helper and constructor behavior do not exist.

**Step 4: Add sparse item merge helper**

In `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`, import `EvidenceItem` and `EvidenceStatus`, then add:

```python
[已省略 33 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def merge_sparse_evidence_items(items: list[EvidenceItem]) -> list[EvidenceItem]:
```

**Step 5: Implement catalog chunking**

Modify `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/catalog_extraction.py`:

```python
from ..chunking import (
    DEFAULT_INPUT_BUDGET_TOKENS,
    build_block_prompt_chunks,
    merge_sparse_evidence_items,
)
from ...cross_lingual.format.segmenter import estimate_tokens
```

Update constructor:

```python
def __init__(
    self,
    provider: LangChainEvidenceProvider,
    input_budget_tokens: int = DEFAULT_INPUT_BUDGET_TOKENS,
):
    self._provider = provider
    self._input_budget_tokens = input_budget_tokens
    self._raw_source_normalizer = RawSourceNormalizer()
```

Replace `run()` with:

```python
[已省略 40 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def run(
```

**Step 6: Run tests**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_catalog_extraction_stage_calls_strong_tier \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_catalog_extraction_stage_chunks_block_prompts_and_keeps_global_block_indices \
  -v
```

Expected: PASS.

**Step 7: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py \
  backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/catalog_extraction.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py
git commit -m "feat: chunk catalog extraction for long documents"
```

## Task 5: Chunk Special Evidence Pass

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/special_evidence.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py`

**Step 1: Write failing record merge test**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py`:

```python
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.contracts import (
```

Also add `merge_special_evidence_records` to the test import list.

**Step 2: Write failing special evidence stage test**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py`:

```python
[已省略 40 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_special_evidence_stage_chunks_long_document_prompts():
```

**Step 3: Run tests to verify they fail**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py::test_merge_special_evidence_records_deduplicates_same_source \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_special_evidence_stage_chunks_long_document_prompts \
  -v
```

Expected: FAIL because merge helper and constructor behavior do not exist.

**Step 4: Add record merge helper**

In `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py`, import `SpecialEvidenceRecord`, then add:

```python
def merge_special_evidence_records(records: list[SpecialEvidenceRecord]) -> list[SpecialEvidenceRecord]:
    """Deduplicate sparse special-evidence records from chunked extraction."""
    by_key: dict[tuple[str, str, int, str], SpecialEvidenceRecord] = {}
    for record in records:
        source = record.raw_source or record.source
        key = (
            record.record_type,
            record.description.strip().casefold(),
            source.block_index if source is not None else -1,
            (source.text_snippet if source is not None else "").strip().casefold(),
        )
        current = by_key.get(key)
        if current is None or record.confidence > current.confidence:
            by_key[key] = record
    return list(by_key.values())
```

**Step 5: Implement special evidence chunking**

Modify `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/special_evidence.py` imports:

```python
from ..chunking import (
    DEFAULT_INPUT_BUDGET_TOKENS,
    build_block_prompt_chunks,
    merge_special_evidence_records,
)
from ...cross_lingual.format.segmenter import estimate_tokens
```

Update constructor:

```python
def __init__(
    self,
    provider: LangChainEvidenceProvider,
    input_budget_tokens: int = DEFAULT_INPUT_BUDGET_TOKENS,
):
    self._provider = provider
    self._input_budget_tokens = input_budget_tokens
    self._raw_source_normalizer = RawSourceNormalizer()
    self._validator = SpecialEvidenceValidator()
```

Replace the one-prompt `run()` body with chunked invocation:

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：summary = self._summarize_items(current_items)
```

**Step 6: Run tests**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_special_evidence_stage_calls_strong_tier \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py::test_special_evidence_stage_chunks_long_document_prompts \
  -v
```

Expected: PASS.

**Step 7: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/chunking.py \
  backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/special_evidence.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py
git commit -m "feat: chunk special evidence extraction"
```

## Task 6: Add Workflow Regression Coverage For Chunked Stages

**Files:**
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_integration.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py` only if constructor injection is needed for testability

**Step 1: Write failing integration test**

Append to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_integration.py`:

```python
[已省略 55 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class ChunkingProvider:
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_integration.py::test_workflow_accepts_chunking_budget_override_for_regression \
  -v
```

Expected: FAIL if `EvidenceExtractionWorkflow.__init__()` has no budget override.

**Step 3: Add workflow constructor injection only if the test needs it**

Modify `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py`:

```python
from .chunking import DEFAULT_INPUT_BUDGET_TOKENS
```

Update constructor:

```python
def __init__(
    self,
    provider: LangChainEvidenceProvider,
    input_budget_tokens: int = DEFAULT_INPUT_BUDGET_TOKENS,
):
    self._relevance_scan = RelevanceScanStage(provider, input_budget_tokens=input_budget_tokens)
    self._catalog_extraction = CatalogExtractionStage(provider, input_budget_tokens=input_budget_tokens)
    self._special_evidence = SpecialEvidenceStage(provider, input_budget_tokens=input_budget_tokens)
    self._group_assignment = GroupAssignmentStage()
    self._source_grounding = SourceGroundingStage()
    self._quality_gate = QualityGateStage()
    self._chain_builder = EvidenceChainBuilder()
    self._graph = self._build_graph()
```

Do not change graph topology.

**Step 4: Run workflow tests**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_integration.py \
  -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py \
  backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_integration.py
git commit -m "test: cover chunked evidence extraction workflow"
```

## Task 7: Update Module Documentation

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/README.md`
- Modify: `progress.txt`

**Step 1: Use @module-guide**

Use `skill:module-guide` because the extraction module behavior changes after implementation and tests pass.

**Step 2: Update module README**

Add a section to `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/README.md` near the stage descriptions:

```markdown
## Long Document Chunking

`extract_evidence/chunking.py` keeps LLM prompts inside a conservative 16k input-token budget.

- Relevance scan chunks `TrackDocument.formatted_text` and merges `DocumentEvidenceMap` values with stable de-duplication.
- Catalog extraction chunks block prompts and preserves original `TrackDocument.blocks[]` indices in `[Block N | ...]` headers.
- Special evidence uses the same block chunks as catalog extraction.
- Documents without blocks fall back to text segmentation and existing text-based grounding.
- Chunking reuses the translation module's token estimator and paragraph/sentence segmenter; it does not add a tokenizer dependency.
```

**Step 3: Record progress**

Append to `progress.txt`:

```text
[2026-05-26] [extract-evidence-long-document-chunking implemented with token-budgeted relevance, catalog, and special-evidence stage chunking] [done]
```

If `progress.txt` contains pre-existing conflict markers, do not resolve unrelated content in this task. Append the new line at the end and mention the pre-existing conflict markers in the final handoff.

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/README.md progress.txt
git commit -m "docs: document evidence extraction chunking"
```

## Task 8: Final Verification

**Files:**
- Verify only

**Step 1: Run focused extraction tests**

Run:

```bash
cd backend && uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_chunking.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_stages.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_integration.py \
  -v
```

Expected: PASS.

**Step 2: Run broader extract-evidence regression suite**

Run:

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence -q
```

Expected: PASS or only known skipped integration tests. If failures appear, inspect whether they are caused by chunk stage labels or prompt expectations and fix before continuing.

**Step 3: Run Ruff**

Run:

```bash
cd backend && uv run ruff check \
  src/core/cross_lingual_process_and_extract_evidence/extract_evidence \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence
```

Expected: PASS.

**Step 4: Review diff**

Run:

```bash
git diff --stat HEAD~8..HEAD
git diff HEAD~8..HEAD -- backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence
```

Expected:

- Changes are limited to extraction chunking, prompt chunk helpers, tests, and module docs.
- No unrelated standardization, DAO, frontend, Rust, or dependency files are included.

**Step 5: Final implementation commit if needed**

If verification required any follow-up fixes:

```bash
git add <changed-files>
git commit -m "fix: stabilize chunked evidence extraction"
```

## Rollback Plan

If chunking causes regressions that cannot be fixed quickly:

1. Revert only commits from this plan with `git revert <commit>`.
2. Keep tests that document the long-document failure only if they are marked skipped with a clear issue note.
3. Do not revert unrelated user or branch changes.

## Notes For Review

- Confirm that stage names with suffixes such as `catalog_extraction/2` do not break any telemetry dashboards. If dashboards require exact names, keep `stage="catalog_extraction"` and add chunk metadata inside the prompt/logs instead.
- Confirm that prompt overhead estimation remains conservative enough for the configured model. This plan intentionally uses the same approximate estimator already accepted by translation.
- Review the `SpecialEvidenceValidator` interaction with chunked special records. Records are still validated against full document blocks, not just chunk text.
