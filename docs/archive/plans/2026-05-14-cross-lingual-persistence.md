# Cross-Lingual Document Persistence Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Persist original/translated markdown documents and associated images from the cross-lingual module to local storage, and expose a typed output schema for downstream consumers.

**Architecture:** Add a persistence layer to the cross-lingual module. A `DocumentPersistenceService` handles file I/O (markdown + images) to a local output directory. The `PipelineState` is extended with `image_paths` so images flow through the LangGraph. A `CrossLingualOutput` Pydantic model serves as the typed contract passed to downstream modules (Phase 3: standardize entities).

**Tech Stack:** Python, Pydantic, pathlib, loguru, pytest

---
**Status:** completed
**Created:** 2026-05-14
**Completed:** 2026-05-14
**PR:** merged

## Context

### Current State

- `TranslationService.run(pages)` returns `TranslationResult` with `formatted_original` (str) and `translated_english` (str) as in-memory strings.
- `PipelineState` carries `pages`, `formatted`, `translation_result` — but no image paths.
- Upstream `ParseResult.pages` contains `FigurePosition` (page, index, caption) and MinerU output zip contains actual image files referenced via `img_path` in markdown.
- No persistence exists in the cross-lingual module. The old version (`PipelineFiles` in `.old_version/src/domain/models.py`) used MinIO — we need local storage first.

### Key Files

| File | Role |
|---|---|
| `backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py` | Data contracts (PipelineState, TranslationResult, etc.) |
| `backend/src/core/cross_lingual_process_and_extract_evidence/workflow.py` | LangGraph orchestrator + TranslationService |
| `backend/src/core/cross_lingual_process_and_extract_evidence/config_context.py` | LLM config injection |
| `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/format/formatter.py` | MarkdownFormatter |
| `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py` | MultiStageTranslator |
| `backend/src/core/ingest_and_digitize_data/parse_document/contracts.py` | ParseResult, PageContent, FigurePosition |
| `backend/src/core/config.py` | Settings singleton |

### Data Flow (After)

```
ParseResult.pages ──┐
                    ▼
              TranslationService.run()
                    │
                    ▼
            TranslationResult
                    │
                    ▼
        DocumentPersistenceService.save()
                    │
                    ├── output_dir/
                    │   ├── original.md
                    │   ├── translated.md
                    │   ├── metadata.json
                    │   └── images/
                    │       ├── page1_fig1.png
                    │       └── ...
                    ▼
            CrossLingualOutput ──→ downstream (Phase 3)
```

---

## Task 1: Extend contracts with persistence and output types

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_contracts.py`

**Step 1: Write the failing tests**

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to existing test_contracts.py
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_contracts.py -v -k "saved_documents or cross_lingual_output or pipeline_state_image" 2>&1 | tail -20`
Expected: FAIL — `SavedDocuments`, `CrossLingualOutput` not defined, `image_paths` field missing from `PipelineState`

**Step 3: Implement the contracts**

Add to `contracts.py`:

```python
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from datetime import datetime
```

Add `image_paths` field to `PipelineState`:

```python
class PipelineState(BaseModel):
    # ... existing fields ...
    image_paths: List[str] = Field(default_factory=list)
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_contracts.py -v -k "saved_documents or cross_lingual_output or pipeline_state_image" 2>&1 | tail -20`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py backend/tests/core/cross_lingual_process_and_extract_evidence/test_contracts.py
git commit -m "feat: add SavedDocuments, CrossLingualOutput contracts and image_paths to PipelineState"
```

---

## Task 2: Implement DocumentPersistenceService

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/persistence.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_persistence.py`

**Step 1: Write the failing tests**

```python
[已省略 108 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# tests/core/cross_lingual_process_and_extract_evidence/test_persistence.py
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_persistence.py -v 2>&1 | tail -20`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.core.cross_lingual_process_and_extract_evidence.persistence'`

**Step 3: Implement DocumentPersistenceService**

Create `backend/src/core/cross_lingual_process_and_extract_evidence/persistence.py`:

```python
[已省略 121 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Local file persistence for cross-lingual documents and images."""
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_persistence.py -v 2>&1 | tail -30`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/persistence.py backend/tests/core/cross_lingual_process_and_extract_evidence/test_persistence.py
git commit -m "feat: add DocumentPersistenceService for local file persistence"
```

---

## Task 3: Wire persistence into TranslationService

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/workflow.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_workflow.py`

**Step 1: Write the failing tests**

```python
[已省略 38 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add to existing test_workflow.py
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_workflow.py -v -k "translation_service_save" 2>&1 | tail -20`
Expected: FAIL — `AttributeError: 'TranslationService' object has no attribute 'save'`

**Step 3: Add save method to TranslationService**

Add to `workflow.py`:

```python
from .persistence import DocumentPersistenceService
from .contracts import CrossLingualOutput
```

Add to `TranslationService.__init__`:

```python
self._persistence = DocumentPersistenceService()
```

Add method to `TranslationService`:

```python
def save(
    self,
    result: TranslationResult,
    output_dir: str,
    doc_id: str,
    image_paths: list[str] | None = None,
) -> CrossLingualOutput:
    """Persist result to local storage and return downstream output contract.

    Args:
        result: TranslationResult from run().
        output_dir: Root output directory.
        doc_id: Unique document identifier.
        image_paths: Optional source image paths to copy.

    Returns:
        CrossLingualOutput for downstream consumers.
    """
    saved = self._persistence.save(result, output_dir, doc_id, image_paths)
    return self._persistence.to_output(result, saved)
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_workflow.py -v -k "translation_service_save" 2>&1 | tail -20`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/workflow.py backend/tests/core/cross_lingual_process_and_extract_evidence/test_workflow.py
git commit -m "feat: wire DocumentPersistenceService into TranslationService"
```

---

## Task 4: Add output_dir config and integrate with existing tests

**Files:**
- Modify: `backend/src/core/config.py` (add `cross_lingual_output_dir` field)
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_integration.py` (if exists, add persistence integration)

**Step 1: Add config field**

Add to `Settings` in `config.py`:

```python
# ── Cross-lingual output ─────────────────────────────────────────────
cross_lingual_output_dir: str = "data/cross_lingual_output"
```

**Step 2: Run existing tests to verify no regression**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v 2>&1 | tail -30`
Expected: All existing tests PASS

**Step 3: Commit**

```bash
git add backend/src/core/config.py
git commit -m "feat: add cross_lingual_output_dir config field"
```

---

## Task 5: Run full test suite and verify

**Files:**
- No new files

**Step 1: Run all cross_lingual tests**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v 2>&1 | tail -40`
Expected: All tests PASS

**Step 2: Run ruff lint check**

Run: `cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/ 2>&1`
Expected: No errors

**Step 3: Final commit (if any lint fixes needed)**

```bash
git add -u
git commit -m "fix: lint fixes for cross_lingual persistence module"
```

---

## Summary of Changes

| File | Action | Description |
|---|---|---|
| `contracts.py` | Modify | Add `SavedDocuments`, `CrossLingualOutput`, `image_paths` to `PipelineState` |
| `persistence.py` | Create | `DocumentPersistenceService` — local file I/O for markdown + images |
| `workflow.py` | Modify | Add `save()` method to `TranslationService`, inject `DocumentPersistenceService` |
| `config.py` | Modify | Add `cross_lingual_output_dir` setting |
| `test_contracts.py` | Modify | Tests for new contract types |
| `test_persistence.py` | Create | Tests for `DocumentPersistenceService` |
| `test_workflow.py` | Modify | Tests for `TranslationService.save()` |
