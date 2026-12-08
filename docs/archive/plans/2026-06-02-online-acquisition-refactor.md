# Online Acquisition Refactor: Separate Link Acquisition from Download

**Status:** completed
**Created:** 2026-06-02
**Completed:** 2026-06-02

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Refactor the online acquisition module to cleanly separate link acquisition (search + Firecrawl) from file download (API OA resolution + direct HTTP), replacing 7 web providers with a single Firecrawl adapter using the adapter pattern.

**Architecture:** Three-phase pipeline — (1) parallel link acquisition from API providers + Firecrawl web search, basic dedup; (2) download by candidate type: DOI/PMID → API OA resolution → download, direct URL → HTTP download; (3) LLM content gate on downloaded PDFs. Rust handles HTTP I/O, Python handles orchestration and business logic.

**Tech Stack:** Python (asyncio, Pydantic, firecrawl-py, loguru), Rust (PyO3, reqwest, tokio), existing net-io crate.

---

## File Map

### New Files
| File | Purpose |
|---|---|
| `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/__init__.py` | Module exports |
| `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/adapter.py` | Abstract WebSearchAdapter ABC |
| `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/firecrawl_adapter.py` | Firecrawl implementation |
| `backend/tests/test_web_search_adapter.py` | Adapter + Firecrawl tests |
| `backend/tests/test_download_phase.py` | Download phase tests |
| `backend/tests/test_workflow_refactored.py` | Refactored workflow integration tests |

### Modified Files
| File | Change |
|---|---|
| `backend/libs/net-io/src/client.rs` | Add `get_bytes()` method |
| `backend/libs/net-io/src/py.rs` | Add `download_file()` PyO3 binding (returns Python dict) |
| `backend/src/core/config.py` | Add `WebSearchConfig` |
| `backend/src/core/.../online_acquisition/contracts.py` | Deprecate WebProvider, add `candidate_links` to response, add `DownloadResult` dataclass |
| `backend/src/core/.../online_acquisition/workflow.py` | Rewrite: 3-phase pipeline |
| `backend/src/core/.../online_acquisition/gateway.py` | Split: search-only + resolve_oa_url + download_file_from_url |
| `backend/src/core/.../online_acquisition/search_service.py` | Remove LANG_PROVIDER_MATRIX web entries + remove web handling from `search_parallel` |
| `backend/src/core/.../online_acquisition/web_providers.py` | Deprecate per-function (not module-level) |
| `backend/src/core/.../online_acquisition/__init__.py` | Update exports |
| `backend/src/core/.../online_acquisition/normalizers.py` | Add `normalize_firecrawl` |
| `backend/tests/.../test_online_acquisition_gateway.py` | Update for new gateway API |
| `backend/tests/.../test_online_acquisition_workflow.py` | Update for new workflow |

### Unchanged Files
| File | Reason |
|---|---|
| `literature_type_classifier.py` | Already implemented, applied post-download |
| `provider_health.py` | Still used for API providers |
| `doi_fallback.py` | Still used as last-resort probe |
| `web/base.py` | Kept for backward compat, not used in new flow |
| `web/*.py` (individual providers) | Deprecated, not deleted |

---

## Task 1: Add `WebSearchConfig` to config.py

**Files:**
- Modify: `backend/src/core/config.py` — after `LiteratureConfig` class (line 192), flat fields after line 368 (after `jstage_proxy`), nested field after line 411 (after `smtp`), `_build_nested` after line 552 (after `smtp` block)
- Test: manual — verify config loads from .env

**Step 1: Add WebSearchConfig class after LiteratureConfig**

In `backend/src/core/config.py`, after the `LiteratureConfig` class (line 192), add:

```python
class WebSearchConfig(BaseModel):
    """Web search provider configuration (adapter-based, currently Firecrawl)."""

    api_key: str = ""
    base_url: str = "https://api.firecrawl.dev"
    timeout: int = 30
    max_results: int = 10
```

**Step 2: Add flat env var fields to Settings**

In the `Settings` class, after `jstage_proxy: str = ""` (line 368), add:

```python
    # ── Web Search flat fields (WEB_SEARCH_*) ───────────────────────────

    WEB_SEARCH_API_KEY: str = ""
    WEB_SEARCH_BASE_URL: str = "https://api.firecrawl.dev"
    WEB_SEARCH_TIMEOUT: int = 30
    WEB_SEARCH_MAX_RESULTS: int = 10
```

**Step 3: Add nested field to Settings**

After `smtp: SMTPConfig` (line 411), add:

```python
    web_search: WebSearchConfig = Field(default_factory=WebSearchConfig, exclude=True)
```

**Step 4: Wire up in `_build_nested` validator**

In the `_build_nested` method, after the `self.smtp = SMTPConfig(...)` block (after line 552, before `return self`), add:

```python
        self.web_search = WebSearchConfig(
            api_key=self.WEB_SEARCH_API_KEY,
            base_url=self.WEB_SEARCH_BASE_URL or "https://api.firecrawl.dev",
            timeout=self.WEB_SEARCH_TIMEOUT or 30,
            max_results=self.WEB_SEARCH_MAX_RESULTS or 10,
        )
```

**Step 5: Add to .env.example**

Append to `backend/.env.example`:

```env
# --- Web Search (Firecrawl) ---
WEB_SEARCH_API_KEY=
WEB_SEARCH_BASE_URL=https://api.firecrawl.dev
WEB_SEARCH_TIMEOUT=30
WEB_SEARCH_MAX_RESULTS=10
```

**Step 6: Verify config loads**

```bash
cd backend && python -c "from src.core.config import get_config; c = get_config(); print(c.web_search.api_key, c.web_search.base_url)"
```

Expected: prints empty key and default base URL.

**Step 7: Commit**

```bash
git add backend/src/core/config.py backend/.env.example
git commit -m "feat(config): add WebSearchConfig for Firecrawl adapter"
```

---

## Task 2: Create WebSearch Adapter Interface

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/__init__.py`
- Create: `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/adapter.py`
- Test: `backend/tests/test_web_search_adapter.py`

**Step 1: Write the failing test**

```python
[已省略 45 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/test_web_search_adapter.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/test_web_search_adapter.py -v
```

Expected: FAIL — module not found.

**Step 3: Create `web_search/__init__.py`**

```python
# backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/__init__.py
"""Web search adapter package — adapter pattern for pluggable search backends."""

from .adapter import SearchLink, WebSearchAdapter, WebSearchResult

__all__ = ["SearchLink", "WebSearchAdapter", "WebSearchResult"]
```

**Step 4: Create `web_search/adapter.py`**

```python
[已省略 68 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web_search/adapter.py
```

**Step 5: Run test to verify it passes**

```bash
cd backend && uv run pytest tests/test_web_search_adapter.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/.../online_acquisition/web_search/ backend/tests/test_web_search_adapter.py
git commit -m "feat(web-search): add abstract WebSearchAdapter interface"
```

---

## Task 3: Implement Firecrawl Adapter

**Files:**
- Create: `backend/src/core/.../online_acquisition/web_search/firecrawl_adapter.py`
- Modify: `backend/tests/test_web_search_adapter.py` (add Firecrawl tests)

**Step 1: Write the failing test**

Append to `backend/tests/test_web_search_adapter.py`:

```python
[已省略 98 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from unittest.mock import AsyncMock, MagicMock, patch
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest tests/test_web_search_adapter.py::TestFirecrawlAdapter -v
```

Expected: FAIL — module not found.

**Step 3: Implement `firecrawl_adapter.py`**

```python
[已省略 139 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/src/core/.../online_acquisition/web_search/firecrawl_adapter.py
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest tests/test_web_search_adapter.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/.../online_acquisition/web_search/firecrawl_adapter.py backend/tests/test_web_search_adapter.py
git commit -m "feat(web-search): implement Firecrawl adapter with search + scrape"
```

---

## Task 4: Add `get_bytes()` and `download_file()` to Rust net-io

**Files:**
- Modify: `backend/libs/net-io/src/client.rs:21-173`
- Modify: `backend/libs/net-io/src/py.rs:14-30, 264-330`

**Step 1: Add `get_bytes()` to HttpClient**

In `backend/libs/net-io/src/client.rs`, after `get_text()` (line 100), add:

```rust
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：/// GET raw bytes with retry. Returns (bytes, final_url, status_code).
```

**Step 2: Add `download_file()` PyO3 function**

In `backend/libs/net-io/src/py.rs`, add a new function after `scrape_web` (around line 130):

```rust
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：/// Download a file from a URL. Returns Python dict {"bytes": <bytes>, "final_url": <str>, "status_code": <int>}.
```

**Key design note:** `serde_json::json!` returns `serde_json::Value`, which PyO3 auto-converts to Python types (`dict`, `bytes`, `str`, `int`). The Python side receives a plain dict `{"bytes": b"...", "final_url": "...", "status_code": 200}` — no Pydantic model needed at the boundary.

**Step 3: Register `download_file` in PyModule**

In the `#[pymodule]` function (line 14), add after `scrape_web`:

```rust
    m.add_function(wrap_pyfunction!(download_file, m)?)?;
```

**Step 4: Build and test**

```bash
cd backend/libs/net-io && maturin develop --release
cd backend && python -c "
import asyncio
from src.utils.rust_io import net_io
async def test():
    result = await net_io.download_file('https://arxiv.org/pdf/2301.00001v1')
    print(type(result))  # <class 'dict'>
    print(f'status={result[\"status_code\"]}, bytes_len={len(result[\"bytes\"])}')
asyncio.run(test())
"
```

Expected: `<class 'dict'>`, status=200, bytes starting with `%PDF`.

**Step 5: Commit**

```bash
git add backend/libs/net-io/src/client.rs backend/libs/net-io/src/py.rs
git commit -m "feat(rust-io): add get_bytes() and download_file() for direct PDF download"
```

---

## Task 5: Refactor gateway.py — Split into search-only + download helpers

**Files:**
- Modify: `backend/src/core/.../online_acquisition/gateway.py`

**Step 1: Add `DownloadResult` dataclass to contracts.py (Rule 22)**

In `backend/src/core/.../online_acquisition/contracts.py`, after `OnlineAcquisitionGatewayResult` (line 167), add:

```python
@dataclass
class DownloadResult:
    """Result of downloading a single file."""

    file_path: Optional[str] = None
    source: str = ""
    doi: Optional[str] = None
    pmcid: Optional[str] = None
    url: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
```

**Step 2: Add `download_file_from_url()` function to gateway.py**

After `_download_pdf_from_candidates` (line 125), add a new function that downloads a single URL. This function **preserves the HTML→PDF redirect handling** from the existing `_download_pdf_from_candidates`:

```python
[已省略 94 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：async def download_file_from_url(
```

**Step 3: Add `resolve_oa_url()` function**

After the new `download_file_from_url`, add:

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def resolve_oa_url(result: OnlineAcquisitionGatewayResult) -> Optional[str]:
```

**Step 4: Keep existing `search_provider()` unchanged**

The existing `search_provider()` (line 264) stays as-is — it calls `call_provider_with_retry` with `action="search"`.

**Step 5: Deprecate `download_from_provider()` with per-function warning**

Add a deprecation warning to `download_from_provider()` (line 285) — **not** module-level:

```python
import warnings as _warnings

async def download_from_provider(...):
    _warnings.warn(
        "download_from_provider is deprecated; use search_provider + resolve_oa_url + download_file_from_url",
        DeprecationWarning,
        stacklevel=2,
    )
    # ... existing implementation unchanged ...
```

**Step 6: Commit**

```bash
git add backend/src/core/.../online_acquisition/gateway.py backend/src/core/.../online_acquisition/contracts.py
git commit -m "refactor(gateway): split into search-only + resolve_oa_url + download_file_from_url"
```

---

## Task 6: Add `normalize_firecrawl` to normalizers.py

**Files:**
- Modify: `backend/src/core/.../online_acquisition/normalizers.py:644-670`

**Step 1: Add firecrawl normalizer function**

Before `NORMALIZER_MAP` (line 644), add:

```python
def normalize_firecrawl(item: Dict[str, Any]) -> OnlineAcquisitionItem:
    """Normalize a Firecrawl search result into an OnlineAcquisitionItem."""
    return OnlineAcquisitionItem(
        source="firecrawl",
        title=_clean_text(item.get("title")),
        authors=[],
        journal=None,
        year=None,
        doi=_clean_text(item.get("doi")),
        url=_clean_text(item.get("url")),
        links=[u for u in [item.get("url")] if u],
        language=None,
        publisher=None,
        issn=None,
        identifiers=[],
        keywords=[],
        literature_type=None,
    )
```

**Step 2: Register in NORMALIZER_MAP**

Add `"firecrawl": normalize_firecrawl` to the `NORMALIZER_MAP` dict (line 644).

**Step 3: Commit**

```bash
git add backend/src/core/.../online_acquisition/normalizers.py
git commit -m "feat(normalizers): add firecrawl normalizer"
```

---

## Task 7: Update contracts.py

**Files:**
- Modify: `backend/src/core/.../online_acquisition/contracts.py`

**Step 1: Deprecate WebProvider fields (keep for backward compat)**

Add deprecation comments to `WebProvider` (line 16), `web_provider` (line 39), and `web_params` (line 42). No code deletion — just mark as deprecated.

**Step 2: Add `candidate_links` field to OnlineAcquisitionResponse**

In `OnlineAcquisitionResponse` (line 111), add a new field after `raw` (line 119):

```python
    candidate_links: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="All candidate download links discovered before download phase",
    )
```

**Step 3: Commit**

```bash
git add backend/src/core/.../online_acquisition/contracts.py
git commit -m "refactor(contracts): deprecate WebProvider, add candidate_links to response, add DownloadResult"
```

---

## Task 8: Rewrite workflow.py — Three-phase pipeline

**Files:**
- Modify: `backend/src/core/.../online_acquisition/workflow.py`

This is the largest change. The new workflow has three distinct phases.

**Step 1: Update imports**

Replace the existing imports (lines 1-21) with:

```python
[已省略 35 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Online acquisition workflow — three-phase pipeline.
```

**Step 2: Keep helper functions**

Keep `_extract_identifiers` (line 35), `_build_query` (line 78), `_build_gateway_identifiers` (line 84), `_resolve_language` (line 88). Remove `_select_initial_provider`, `_build_provider_chain` (replaced by parallel search).

**Step 3: Define `_acquire_links_api()` — parallel API provider search**

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# API providers to search (order matters for result priority)
```

**Step 4: Define `_acquire_links_firecrawl()` — web search**

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：async def _acquire_links_firecrawl(
```

**Step 5: Define `_merge_and_dedupe()` — basic dedup**

```python
[已省略 55 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _merge_and_dedupe(
```

**Step 6: Define `_download_candidates()` — Phase 2 download**

```python
[已省略 85 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：async def _download_candidates(
```

**Step 7: Rewrite `online_acquisition_workflow()`**

```python
[已省略 131 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：async def online_acquisition_workflow(payload: Dict[str, Any]) -> Dict[str, Any]:
```

**Step 8: Update `__init__.py` exports**

In `backend/src/core/.../online_acquisition/__init__.py`, add:
- `from .web_search import SearchLink, WebSearchAdapter, WebSearchResult`
- `from .gateway import download_file_from_url, resolve_oa_url`
- `from .contracts import DownloadResult`

**Step 9: Commit**

```bash
git add backend/src/core/.../online_acquisition/workflow.py backend/src/core/.../online_acquisition/__init__.py
git commit -m "refactor(workflow): three-phase pipeline — parallel link acquisition, download, LLM gate"
```

---

## Task 9: Update search_service.py — Remove web provider routing

**Files:**
- Modify: `backend/src/core/.../online_acquisition/search_service.py`

**Step 1: Remove web provider entries from LANG_PROVIDER_MATRIX**

In `LANG_PROVIDER_MATRIX` (lines 24-78), remove all `{"route": "web", "provider": ...}` entries. Keep only `{"route": "api", "provider": ...}` entries. The matrix now only controls API provider ordering by language.

Updated matrix:

```python
[已省略 50 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：LANG_PROVIDER_MATRIX: Dict[str, List[ProviderPlanItem]] = {
```

**Step 2: Update `search_multilingual` to remove web provider handling**

In `search_multilingual` (line 222), remove the branch that handles `route == "web"` (lines ~250-260). All providers in the matrix are now API-only.

**Step 3: Update `search_parallel` to remove web provider handling**

In `search_parallel` (lines 302-315), remove the `else` branch that imports and calls `call_web_provider`. Replace with an API-only path:

```python
    async def _search_one(item: ProviderPlanItem) -> List[Dict[str, Any]]:
        async with sem:
            result = await search_provider(
                provider=item["provider"],
                query=query,
                limit=candidate_limit,
            )
            items = normalize_items(result.provider, result.items) if result.success else []
            return [_normalize_candidate(i.model_dump(), item) for i in items]
```

Also replace `import logging` + `logging.getLogger(__name__).warning(...)` (lines 323-325) with `from loguru import logger` + `logger.warning(...)`.

**Step 4: Commit**

```bash
git add backend/src/core/.../online_acquisition/search_service.py
git commit -m "refactor(search-service): remove web provider routing from LANG_PROVIDER_MATRIX and search_parallel"
```

---

## Task 10: Deprecate web_providers.py (per-function, not module-level)

**Files:**
- Modify: `backend/src/core/.../online_acquisition/web_providers.py`

**Step 1: Add per-function deprecation warnings**

Add `import warnings as _warnings` at the top. Then add deprecation warning to `call_web_provider` (line 66):

```python
async def call_web_provider(...) -> OnlineAcquisitionGatewayResult:
    """Unified entry point for web providers.

    .. deprecated::
        Use ``web_search.firecrawl_adapter.FirecrawlAdapter`` instead.
    """
    _warnings.warn(
        "call_web_provider is deprecated; use FirecrawlAdapter from web_search module",
        DeprecationWarning,
        stacklevel=2,
    )
    # ... existing implementation unchanged ...
```

**Note:** Do **not** add a module-level `warnings.warn()` — that fires on every import including when other modules import types from contracts.py that happen to transitively import this module.

**Step 2: Keep all existing code unchanged**

Do not delete any code — existing callers may still depend on it.

**Step 3: Commit**

```bash
git add backend/src/core/.../online_acquisition/web_providers.py
git commit -m "refactor(web-providers): add per-function deprecation warning"
```

---

## Task 11: Write integration tests

**Files:**
- Create: `backend/tests/test_download_phase.py`
- Create: `backend/tests/test_workflow_refactored.py`

**Step 1: Write download phase tests**

```python
[已省略 137 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/test_download_phase.py
```

**Step 2: Write workflow integration tests**

```python
[已省略 95 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/test_workflow_refactored.py
```

**Step 3: Run all tests**

```bash
cd backend && uv run pytest tests/test_download_phase.py tests/test_workflow_refactored.py tests/test_web_search_adapter.py -v
```

Expected: PASS.

**Step 4: Commit**

```bash
git add backend/tests/test_download_phase.py backend/tests/test_workflow_refactored.py
git commit -m "test: add download phase and workflow integration tests"
```

---

## Task 12: Run full test suite and fix regressions

**Step 1: Run existing tests**

```bash
cd backend && uv run pytest tests/ -v --tb=short 2>&1 | head -100
```

**Step 2: Fix any failing tests**

Key areas to check:
- `test_online_acquisition_gateway.py` — may need updates for new gateway API
- `test_online_acquisition_workflow.py` — needs rewrite for new workflow shape
- `test_online_acquisition_search_service.py` — LANG_PROVIDER_MATRIX changes

**Step 3: Commit fixes**

```bash
git add -A
git commit -m "fix(tests): update tests for refactored online acquisition module"
```

---

## Task 13: Documentation and cleanup

**Step 1: Update progress.txt**

```
[2026-06-02] [Online acquisition refactor: separate link acquisition from download, Firecrawl adapter] [IN_PROGRESS]
```

**Step 2: Record lesson in lesson.md**

Record any debugging or iteration notes.

**Step 3: Archive old docs if any**

Move any outdated architecture docs to `docs/archive/`.

**Step 4: Final commit**

```bash
git add -A
git commit -m "docs: update progress and lessons for online acquisition refactor"
```

---

## Execution Order Summary

| Order | Task | Dependencies | Estimated Size |
|---|---|---|---|
| 1 | WebSearchConfig in config.py | None | Small |
| 2 | WebSearch Adapter interface | None | Small |
| 3 | Firecrawl Adapter | Task 2 | Medium |
| 4 | Rust get_bytes + download_file | None | Medium |
| 5 | Refactor gateway.py + DownloadResult dataclass | Task 4 | Medium |
| 6 | Add normalize_firecrawl | None | Small |
| 7 | Update contracts.py (candidate_links) | None | Small |
| 8 | Rewrite workflow.py | Tasks 2,3,5,6,7 | Large |
| 9 | Update search_service.py (matrix + search_parallel) | None | Small |
| 10 | Deprecate web_providers.py (per-function) | None | Trivial |
| 11 | Integration tests | Tasks 2-8 | Medium |
| 12 | Fix regressions | Task 11 | Variable |
| 13 | Documentation | Task 12 | Small |

Tasks 1, 2, 4, 6, 7, 9, 10 can be done in parallel (no dependencies on each other).

---

## Review Fix Log

All 13 issues from the plan review have been addressed:

| # | Issue | Fix |
|---|---|---|
| 1 | Missing function definitions | All 6 functions now have complete implementations |
| 2 | Truncated code blocks | All code blocks complete (Rust PyO3, workflow rewrite) |
| 3 | Rust/Python interface mismatch | PyO3 binding returns dict via `serde_json::json!`; test mock expects dict ✓ |
| 4 | `candidate_links` field missing | Added to `OnlineAcquisitionResponse` in Task 7 |
| 5 | `search_provider` missing `await` | Added `await` in both `_acquire_links_api._search_one` and `_download_candidates._download_one` |
| 6 | HTML redirect handling lost | `download_file_from_url` now uses queue-based approach ported from `_download_pdf_from_candidates`; test covers HTML→PDF |
| 7 | `search_parallel` not updated | Task 9 Step 3 now removes web provider handling from `search_parallel` |
| 8 | Firecrawl SDK Pydantic response | Added `_to_dict()` helper that handles both dict and Pydantic model returns; test covers Pydantic case |
| 9 | Line number inaccuracies | Corrected: flat fields after line 368, nested field after line 411, `_build_nested` after line 552 |
| 10 | Module-level deprecation | Changed to per-function `warnings.warn()` in `call_web_provider` |
| 11 | stdlib logging | All new code uses `loguru.logger` per project convention |
| 12 | Bare dict return | Created `DownloadResult` dataclass (Rule 22); `_download_candidates` returns `List[DownloadResult]` |
| 13 | Missing `return_exceptions=True` | Added to all `asyncio.gather` calls in workflow (phase 1 + phase 2 + firecrawl scrape) |
