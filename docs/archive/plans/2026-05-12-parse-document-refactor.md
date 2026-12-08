# Parse Document Module Refactor Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Status:** completed
**Created:** 2026-05-12
**Completed:** 2026-05-13
**PR:** —

**Goal:** Refactor the `parse_document` module into two sub-modules (MinerU-remote and MinerU-local) with an orchestrator pattern, shared utilities, and clear input/output schemas.

**Architecture:** The module will be restructured into three sub-directories (`remote/`, `local/`, `common/`) with a `DocumentParseOrchestrator` implementing the `ParserStrategy` interface. The orchestrator will attempt remote parsing first, then fallback to local on any exception. A `ParseDocumentService` facade will expose public methods (`parse`, `save`, `dedup`, `parse_and_save`) and delegate to the orchestrator.

**Tech Stack:** Python, Pydantic, httpx, PyMuPDF, Pillow, rust_io.files, loguru

---

## Task 1: Add Configuration to `config.py`

**Files:**
- Modify: `backend/src/core/config.py:84-94`
- Test: `backend/tests/core/test_config.py`

**Step 1: Write the failing test**

```python
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/test_parse_document_config.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/test_parse_document_config.py -v`
Expected: FAIL with "cannot import name 'ParseDocumentConfig'"

**Step 3: Write minimal implementation**

Add to `backend/src/core/config.py` after `MinerUConfig` class:

```python
class ParseDocumentConfig(BaseModel):
    """Parse document module configuration."""

    mineru_remote_api_token: str = ""
    mineru_remote_poll_interval: float = 2.0
    mineru_remote_max_poll_attempts: int = 150
    mineru_local_model_server_url: str = "http://localhost:8001"
    mineru_local_model_id: str = "opendatalab/MinerU2.5-Pro-2604-1.2B"
    mineru_local_timeout: float = 120.0
    mineru_local_dpi: int = 200
```

Add flat fields to `Settings` class:

```python
    # ── Parse Document flat fields (MINERU_REMOTE_* / MINERU_LOCAL_*) ───

    mineru_remote_api_token: str = ""
    mineru_remote_poll_interval: float = 2.0
    mineru_remote_max_poll_attempts: int = 150
    mineru_local_model_server_url: str = "http://localhost:8001"
    mineru_local_model_id: str = "opendatalab/MinerU2.5-Pro-2604-1.2B"
    mineru_local_timeout: float = 120.0
    mineru_local_dpi: int = 200
```

Add nested model to `Settings`:

```python
    parse_document: ParseDocumentConfig = Field(default_factory=ParseDocumentConfig, exclude=True)
```

Add builder in `_build_nested`:

```python
        self.parse_document = ParseDocumentConfig(
            mineru_remote_api_token=self.mineru_remote_api_token,
            mineru_remote_poll_interval=self.mineru_remote_poll_interval,
            mineru_remote_max_poll_attempts=self.mineru_remote_max_poll_attempts,
            mineru_local_model_server_url=self.mineru_local_model_server_url,
            mineru_local_model_id=self.mineru_local_model_id,
            mineru_local_timeout=self.mineru_local_timeout,
            mineru_local_dpi=self.mineru_local_dpi,
        )
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/test_parse_document_config.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/config.py backend/tests/core/test_parse_document_config.py
git commit -m "feat: add ParseDocumentConfig to global config"
```

---

## Task 2: Extend Data Contracts

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/contracts.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_contracts.py`

**Step 1: Write the failing test**

```python
[已省略 77 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_new_contracts.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_new_contracts.py -v`
Expected: FAIL with "cannot import name 'SavedFiles'"

**Step 3: Write minimal implementation**

Add to `backend/src/core/ingest_and_digitize_data/parse_document/contracts.py`:

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from dataclasses import dataclass
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_new_contracts.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/contracts.py backend/tests/core/ingest_and_digitize_data/parse_document/test_new_contracts.py
git commit -m "feat: extend data contracts with SavedFiles, DedupResult, ParseAndSaveResult"
```

---

## Task 3: Create Common Module

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/common/__init__.py`
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/common/parsers.py`
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/common/converters.py`
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/common/constants.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_common.py`

**Step 1: Write the failing test**

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_common.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_common.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

Create `backend/src/core/ingest_and_digitize_data/parse_document/common/__init__.py`:

```python
"""Common utilities for document parsing."""
```

Create `backend/src/core/ingest_and_digitize_data/parse_document/common/constants.py`:

```python
"""Constants for document parsing."""
from __future__ import annotations

DEFAULT_DPI = 200
DEFAULT_TIMEOUT = 120.0
DEFAULT_POLL_INTERVAL = 2.0
DEFAULT_MAX_POLL_ATTEMPTS = 150
DEFAULT_MODEL_SERVER_URL = "http://localhost:8001"
DEFAULT_MODEL_ID = "opendatalab/MinerU2.5-Pro-2604-1.2B"
```

Create `backend/src/core/ingest_and_digitize_data/parse_document/common/parsers.py`:

```python
[已省略 37 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""HTML parsers for document content extraction."""
```

Create `backend/src/core/ingest_and_digitize_data/parse_document/common/converters.py`:

```python
[已省略 89 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Content conversion utilities."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_common.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/common/
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_common.py
git commit -m "feat: create common module with parsers and converters"
```

---

## Task 4: Create Remote Parser Module

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/remote/__init__.py`
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/remote/parser.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_remote_parser.py`

**Step 1: Write the failing test**

```python
[已省略 33 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_remote_parser.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_remote_parser.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

Create `backend/src/core/ingest_and_digitize_data/parse_document/remote/__init__.py`:

```python
"""Remote MinerU parser module."""
```

Create `backend/src/core/ingest_and_digitize_data/parse_document/remote/parser.py`:

Move content from `mineru_parser.py` and rename class to `MinerURemoteParser`. Update `name` property to return `"mineru-remote"`.

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_remote_parser.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/remote/
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_remote_parser.py
git commit -m "feat: create remote parser module with MinerURemoteParser"
```

---

## Task 5: Create Local Parser Module

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/local/__init__.py`
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/local/parser.py`
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/local/helpers.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_local_parser.py`

**Step 1: Write the failing test**

```python
[已省略 37 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_local_parser.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_local_parser.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

Create `backend/src/core/ingest_and_digitize_data/parse_document/local/__init__.py`:

```python
"""Local MinerU parser module."""
```

Create `backend/src/core/ingest_and_digitize_data/parse_document/local/helpers.py`:

Move `_pdf_to_images` and `_image_to_base64` from `mineru_local_parser.py`.

Create `backend/src/core/ingest_and_digitize_data/parse_document/local/parser.py`:

Move `MinerULocalParser` from `mineru_local_parser.py`. Update `name` property to return `"mineru-local"`. Import helpers from `helpers.py`.

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_local_parser.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/local/
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_local_parser.py
git commit -m "feat: create local parser module with MinerULocalParser"
```

---

## Task 6: Create Orchestrator

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/orchestrator.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_orchestrator.py`

**Step 1: Write the failing test**

```python
[已省略 95 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_orchestrator.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_orchestrator.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

Create `backend/src/core/ingest_and_digitize_data/parse_document/orchestrator.py`:

```python
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Document parse orchestrator with remote-first fallback."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_orchestrator.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/orchestrator.py
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_orchestrator.py
git commit -m "feat: create DocumentParseOrchestrator with remote-first fallback"
```

---

## Task 7: Refactor ParseDocumentService

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/service.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_service.py`

**Step 1: Write the failing test**

```python
[已省略 96 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_new_service.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_new_service.py -v`
Expected: FAIL with "TypeError: __init__() got an unexpected keyword argument 'orchestrator'"

**Step 3: Write minimal implementation**

Refactor `backend/src/core/ingest_and_digitize_data/parse_document/service.py`:

```python
[已省略 117 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Public service interface for document parsing."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_new_service.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/service.py
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_new_service.py
git commit -m "feat: refactor ParseDocumentService with new methods"
```

---

## Task 8: Update `__init__.py` with Factory Method

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/__init__.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_init.py`

**Step 1: Write the failing test**

```python
[已省略 65 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/ingest_and_digitize_data/parse_document/test_init.py
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_init.py -v`
Expected: FAIL with "cannot import name 'create_parse_service'"

**Step 3: Write minimal implementation**

Refactor `backend/src/core/ingest_and_digitize_data/parse_document/__init__.py`:

```python
[已省略 74 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Document parsing module — MinerU VLM engine."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_init.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/__init__.py
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_init.py
git commit -m "feat: add factory method and update exports"
```

---

## Task 9: Clean Up Old Files

**Files:**
- Delete: `backend/src/core/ingest_and_digitize_data/parse_document/mineru_parser.py`
- Delete: `backend/src/core/ingest_and_digitize_data/parse_document/mineru_local_parser.py`
- Delete: `backend/src/core/ingest_and_digitize_data/parse_document/parser_factory.py`
- Delete: `backend/src/core/ingest_and_digitize_data/parse_document/mineru_parse/`

**Step 1: Verify no imports from old files**

```bash
cd backend
grep -r "from .mineru_parser import" src/ tests/ || echo "No imports found"
grep -r "from .mineru_local_parser import" src/ tests/ || echo "No imports found"
grep -r "from .parser_factory import" src/ tests/ || echo "No imports found"
grep -r "ParserFactory" src/ tests/ || echo "No references found"
```

**Step 2: Update any remaining imports**

If any imports found, update them to use new module paths.

**Step 3: Delete old files**

```bash
rm backend/src/core/ingest_and_digitize_data/parse_document/mineru_parser.py
rm backend/src/core/ingest_and_digitize_data/parse_document/mineru_local_parser.py
rm backend/src/core/ingest_and_digitize_data/parse_document/parser_factory.py
rm -rf backend/src/core/ingest_and_digitize_data/parse_document/mineru_parse/
rm -rf backend/src/core/ingest_and_digitize_data/parse_document/__pycache__/
```

**Step 4: Run all tests to verify**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/ -v`
Expected: All tests PASS

**Step 5: Commit**

```bash
git add -A backend/src/core/ingest_and_digitize_data/parse_document/
git commit -m "chore: remove old parser files and mineru_parse directory"
```

---

## Task 10: Update Existing Tests

**Files:**
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_mineru_parser.py`
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_mineru_local_parser.py`
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_parser_factory.py`

**Step 1: Update test imports**

Update `test_mineru_parser.py` to import from new location:

```python
from src.core.ingest_and_digitize_data.parse_document.remote.parser import MinerURemoteParser
```

Update `test_mineru_local_parser.py` to import from new location:

```python
from src.core.ingest_and_digitize_data.parse_document.local.parser import MinerULocalParser
```

**Step 2: Update test class references**

Update `MinerUParser` references to `MinerURemoteParser`.

**Step 3: Delete `test_parser_factory.py`**

```bash
rm backend/tests/core/ingest_and_digitize_data/parse_document/test_parser_factory.py
```

**Step 4: Run all tests to verify**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/ -v`
Expected: All tests PASS

**Step 5: Commit**

```bash
git add backend/tests/core/ingest_and_digitize_data/parse_document/
git commit -m "refactor: update existing tests for new module structure"
```

---

## Task 11: Run Integration Tests

**Files:**
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_integration.py`

**Step 1: Update integration test imports**

Update imports to use new module structure.

**Step 2: Add orchestrator fallback test**

```python
@pytest.mark.integration
@pytest.mark.asyncio
async def test_orchestrator_fallback_integration():
    """Test orchestrator fallback with real services."""
    from src.core.ingest_and_digitize_data.parse_document import create_parse_service

    service = create_parse_service()

    # This test requires either remote API token or local model-server
    # It will test the fallback mechanism in a real environment
    try:
        result = await service.parse("https://example.com/test.pdf")
        assert result.parser_used in ("mineru-remote", "mineru-local")
    except Exception as e:
        # Expected if neither remote nor local is available
        assert isinstance(e, ParserExhaustedError)
```

**Step 3: Run integration tests**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_integration.py -v -m integration`
Expected: Tests run (may skip if services not available)

**Step 4: Commit**

```bash
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_integration.py
git commit -m "test: update integration tests for new module structure"
```

---

## Task 12: Run All Tests and Lint

**Step 1: Run all unit tests**

```bash
cd backend
uv run pytest tests/core/ingest_and_digitize_data/parse_document/ -v
```

Expected: All tests PASS

**Step 2: Run linter**

```bash
cd backend
uv run ruff check src/core/ingest_and_digitize_data/parse_document/
```

Expected: No errors

**Step 3: Fix any lint issues**

If lint errors found, fix them.

**Step 4: Run tests again**

```bash
cd backend
uv run pytest tests/core/ingest_and_digitize_data/parse_document/ -v
```

Expected: All tests PASS

**Step 5: Commit**

```bash
git add -A backend/src/core/ingest_and_digitize_data/parse_document/
git commit -m "fix: resolve lint issues in parse_document module"
```

---

## Task 13: Update README.md

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/README.md`

**Step 1: Update architecture diagram**

```markdown
## Architecture

```
caller
  -> ParseDocumentService          # public entry point (facade)
       -> DocumentParseOrchestrator # remote-first fallback strategy
            -> MinerURemoteParser   # official MinerU API (remote)
            -> MinerULocalParser    # model-server VLM (local)
       -> rust_io.files            # file I/O (write MD, dedup)

Data flow:
  PDF -> [Remote API / Local VLM] -> ParseResult -> SavedFiles
```
```

**Step 2: Update public API section**

Update to reflect new methods: `parse`, `save`, `dedup`, `parse_and_save`.

**Step 3: Update configuration section**

Add `ParseDocumentConfig` documentation.

**Step 4: Update examples**

Update code examples to use `create_parse_service()`.

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/README.md
git commit -m "docs: update README.md for new module structure"
```

---

## Task 14: Generate Module Guide

**Step 1: Use module-guide skill**

Run `skill:module-guide` to generate comprehensive developer documentation.

**Step 2: Review generated documentation**

Ensure all public APIs, architecture, and usage patterns are documented.

**Step 3: Save to docs/**

Save the generated guide to `docs/modules/parse_document_guide.md`.

**Step 4: Commit**

```bash
git add docs/modules/parse_document_guide.md
git commit -m "docs: generate parse_document module guide"
```

---

## Task 15: Final Verification

**Step 1: Run complete test suite**

```bash
cd backend
uv run pytest tests/ -v
```

Expected: All tests PASS

**Step 2: Run linter on all code**

```bash
cd backend
uv run ruff check src/
```

Expected: No errors

**Step 3: Update progress.txt**

```bash
echo "[2026-05-12] [parse_document module refactor] [completed]" >> progress.txt
```

**Step 4: Update lesson.md**

Document any lessons learned during the refactor.

**Step 5: Final commit**

```bash
git add -A
git commit -m "chore: complete parse_document module refactor"
```

---

## Summary

This plan refactors the `parse_document` module into:

1. **Configuration**: `ParseDocumentConfig` in `config.py`
2. **Common module**: `common/` with shared parsers and converters
3. **Remote module**: `remote/` with `MinerURemoteParser`
4. **Local module**: `local/` with `MinerULocalParser` and helpers
5. **Orchestrator**: `DocumentParseOrchestrator` with remote-first fallback
6. **Service facade**: `ParseDocumentService` with `parse`, `save`, `dedup`, `parse_and_save`
7. **Factory**: `create_parse_service()` in `__init__.py`

The orchestrator tries remote first, falls back to local on any exception, and raises `ParserExhaustedError` if both fail.
