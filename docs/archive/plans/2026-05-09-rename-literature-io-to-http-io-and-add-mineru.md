# Rename literature-io to http-io + Add MinerU API Support

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Rename the `literature-io` Rust crate to `http-io` (reflecting its role as the HTTP/web I/O layer) and add MinerU document parsing API support as a new provider.

**Architecture:** The `http-io` crate remains an `rlib` accessed via the `rust-io` facade (`rust_io.http` Python module). MinerU integration adds 4 new async Python functions (`mineru_create_task`, `mineru_get_result`, `mineru_batch_submit`, `mineru_batch_result`) backed by a new `mineru.rs` module with strongly-typed request structs and `serde_json::Value` responses (to avoid deserialization failures from API changes). The existing literature provider functions stay unchanged under the same crate.

**Tech Stack:** Rust (reqwest, serde, tokio, pyo3), Python (gateway integration)

---

## Part A: Rename literature-io → http-io

### Task 1: Rename crate directory and Cargo.toml

**Files:**
- Rename: `backend/libs/literature-io/` → `backend/libs/http-io/`
- Modify: `backend/libs/http-io/Cargo.toml`
- Modify: `backend/libs/rust-io/Cargo.toml`

**Step 1: Rename directory**

```bash
cd /data/[redacted-user]/Projects/01_ACMG_Lingua
git mv backend/libs/literature-io backend/libs/http-io
```

**Step 2: Update http-io/Cargo.toml**

Change `name` and `lib.name`:

```toml
[package]
name = "http-io"
version = "0.1.0"
edition = "2024"
description = "High-performance HTTP/web I/O for LinguaSeeker"

[lib]
name = "http_io"
crate-type = ["rlib"]
```

Keep all `[dependencies]` unchanged.

**Step 3: Update rust-io/Cargo.toml dependency**

```toml
[dependencies]
pyo3 = { version = "0.28.2", features = ["extension-module"] }
pyo3-async-runtimes = { version = "0.28", features = ["tokio-runtime"] }
files-io = { path = "../files-io" }
http-io = { path = "../http-io" }
```

**Step 4: Verify it compiles**

```bash
cd backend/libs/http-io && cargo check
cd backend/libs/rust-io && cargo check
```

Expected: both compile without errors (just a rename, no code changes yet).

**Step 5: Commit**

```bash
git add backend/libs/http-io backend/libs/rust-io/Cargo.toml
git commit -m "refactor: rename literature-io crate to http-io"
```

---

### Task 2: Update rust-io facade to use http_io module name

**Files:**
- Modify: `backend/libs/rust-io/src/lib.rs`

**Step 1: Update lib.rs imports and registrations**

Replace all `literature_io::` references with `http_io::`. Change the Python submodule name from `"literature"` to `"http"`, and the `register_submodule` name from `"rust_io.literature"` to `"rust_io.http"`.

```rust
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use pyo3::prelude::*;
```

**Step 2: Verify compilation**

```bash
cd backend/libs/rust-io && cargo check
```

**Step 3: Commit**

```bash
git add backend/libs/rust-io/src/lib.rs
git commit -m "refactor: update rust-io facade to use http_io module name"
```

---

### Task 3: Update Python imports from rust_io.literature to rust_io.http

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/gateway.py`
- Modify: `backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/web/base.py`
- Modify: `backend/tests/core/ingest_and_digitize_data/document_acquisition/online_acquisition/test_gateway.py`

**Step 1: Update gateway.py**

Replace all `import rust_io.literature as literature_io` with `import rust_io.http as http_io` and update all call sites from `literature_io.` to `http_io.`. Also update docstrings and comments.

Key changes:
- Line 1: docstring `literature_io` → `http_io`
- Line 128: docstring `literature_io.fetch_one` → `http_io.fetch_one`
- Line 156: docstring `literature_io FetchResult` → `http_io FetchResult`
- Line 194: docstring `literature_io.fetch_one` → `http_io.fetch_one`
- Line 196: `import rust_io.literature as literature_io` → `import rust_io.http as http_io`
- Line 200: error message `"literature_io not available"` → `"http_io not available"`
- Line 206: `literature_io.fetch_one` → `http_io.fetch_one`

**Step 2: Update web/base.py**

Replace `import rust_io.literature as literature_io` with `import rust_io.http as http_io` and update calls:
- Line 40: `import rust_io.literature as literature_io` → `import rust_io.http as http_io`
- Line 41: `literature_io.extract_pdf_links` → `http_io.extract_pdf_links`
- Line 63: `import rust_io.literature as literature_io` → `import rust_io.http as http_io`
- Line 64: `literature_io.scrape_html` → `http_io.scrape_html`

**Step 3: Update test_gateway.py**

Update mock patch strings from `rust_io.literature` to `rust_io.http` and `literature_io` references in test names/comments.

**Step 4: Run tests**

```bash
cd backend && uv run pytest tests/core/ingest_and_digitize_data/document_acquisition/online_acquisition/test_gateway.py -v
```

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/document_acquisition/online_acquisition/ \
       backend/tests/core/ingest_and_digitize_data/document_acquisition/online_acquisition/test_gateway.py
git commit -m "refactor: update Python imports from rust_io.literature to rust_io.http"
```

---

### Task 4: Update http-io README and documentation

**Files:**
- Modify: `backend/libs/http-io/README.md`
- Modify: `AGENTS.md` (if it references literature-io)

**Step 1: Update README.md**

Rewrite `backend/libs/http-io/README.md`:

```markdown
# http-io

Rust library for HTTP/web I/O operations in LinguaSeeker. **Not a standalone Python module** — accessed via the `rust_io.http` facade.

## From Python

```python
import rust_io.http as http_io

# Literature search
result = await http_io.fetch_one("crossref", "search", {"query": "CRISPR", "limit": 10})

# MinerU document parsing
task = await http_io.mineru_create_task("https://example.com/paper.pdf", token="...")
result = await http_io.mineru_get_result(task["task_id"], token="...")
```

## Build & Test

```bash
cargo build
cargo test
```

The Python extension is built from the `rust-io` crate (the facade):

```bash
cd backend
uv run maturin develop --release -m libs/rust-io/Cargo.toml
```

## Module Structure

```
src/
├── lib.rs              # Public modules (rlib, no #[pymodule])
├── py.rs               # Python binding layer: param parsing + provider dispatch
├── client.rs           # HTTP client (reqwest + retry + proxy)
├── error.rs            # GatewayError with Python exception mapping
├── types.rs            # Shared types: Action, FetchParams, FetchResult
├── scraper.rs          # Generic web scraping
├── mineru.rs           # MinerU document parsing API client
└── providers/          # Data source implementations
    ├── mod.rs
    ├── crossref.rs
    ├── openalex.rs
    ├── europepmc.rs
    ├── pmc.rs
    ├── doaj.rs
    ├── jstage.rs
    └── unpaywall.rs
```

### Call Chain

```
Python call
  → rust_io.http.fetch_one        (facade, in rust-io/src/lib.rs)
    → http_io::py::fetch_one      (py.rs: param parsing, type conversion)
      → execute_provider()        (provider dispatch)
        → providers/xxx.rs        (API call via client.rs)
    → pythonize → Python dict

Python call
  → rust_io.http.mineru_create_task  (facade)
    → http_io::py::mineru_create_task (py.rs)
      → http_io::mineru::create_task  (mineru.rs: HTTP POST to MinerU API)
    → pythonize → Python dict
```

## Python API

### Literature Providers

```python
async def fetch_one(provider, action, params, timeout_ms=None, max_retries=None, proxy=None) -> dict
async def fetch_multi(providers, action, params, timeout_ms=None, max_retries=None, proxy=None) -> list[dict]
async def scrape_web(provider, action, params, timeout_ms=None, max_retries=None, proxy=None) -> dict
def scrape_html(html, css_selector) -> list[dict]
def extract_pdf_links(html, base_url) -> list[str]
```

### MinerU Document Parsing

```python
async def mineru_create_task(url, token, model_version="vlm", is_ocr=False, enable_formula=True, enable_table=True, language="ch", data_id=None, page_ranges=None, no_cache=False, cache_tolerance=900, timeout_ms=None, proxy=None) -> dict
async def mineru_get_result(task_id, token, timeout_ms=None, proxy=None) -> dict
async def mineru_batch_submit(files, token, model_version="vlm", enable_formula=True, enable_table=True, language="ch", no_cache=False, cache_tolerance=900, timeout_ms=None, proxy=None) -> dict
async def mineru_batch_result(batch_id, token, timeout_ms=None, proxy=None) -> dict
```

### params dict (literature providers)

```python
{
    "query": "CRISPR gene editing",
    "limit": 20,
    "raw": False,
    "selected_index": 0,
    "selected_title": "...",
    "detail_link": "https://...",
    "identifiers": {
        "doi": "10.1234/xxx",
        "pmid": "12345678",
        "pmcid": "PMC1234567",
        "issn": "1234-5678",
    },
}
```

### FetchResult (literature providers)

```python
{
    "provider": "crossref",
    "success": True,
    "items": [...],
    "downloads": [...],
    "warnings": [],
    "raw": {...},
    "meta": {...},
}
```

## Adding a New Literature Provider

1. Create `src/providers/myprovider.rs`:

```rust
use crate::client::HttpClient;
use crate::error::GatewayError;
use crate::types::{FetchParams, FetchResult};

pub struct MyProvider;

impl MyProvider {
    pub async fn search(
        client: &HttpClient,
        params: &FetchParams,
    ) -> Result<FetchResult, GatewayError> {
        let query = params.query.as_deref().unwrap_or_default();
        let params = serde_json::json!({ "q": query, "size": params.limit.unwrap_or(20) });
        let json = client.get_json("https://api.example.com/search", &params).await?;

        let items = json
            .get("results")
            .and_then(|v| v.as_array())
            .map(|a| a.to_vec())
            .unwrap_or_default();

        Ok(FetchResult {
            provider: "myprovider".into(),
            success: true,
            items,
            downloads: vec![],
            warnings: vec![],
            raw: Some(json),
            meta: None,
        })
    }
}
```

2. Register in `src/providers/mod.rs`:

```rust
mod myprovider;
pub use myprovider::MyProvider;
```

3. Add dispatch in `src/py.rs` `execute_provider()`:

```rust
("myprovider", Action::Search) => MyProvider::search(client, params).await,
```

Python can then call `fetch_one("myprovider", "search", {...})`.

## Dependencies

| Crate | Purpose |
|-------|---------|
| pyo3 | Python bindings |
| pyo3-async-runtimes | async fn -> Python coroutine |
| pythonize | Rust values -> Python objects |
| reqwest | HTTP client |
| tokio | Async runtime |
| scraper | HTML parsing |
| serde / serde_json | JSON serialization |
| thiserror | Error type derivation |
| url | URL parsing |
| urlencoding | URL encoding |
```

**Step 2: Commit**

```bash
git add backend/libs/http-io/README.md
git commit -m "docs: update http-io README with MinerU API docs"
```

---

## Part B: Add MinerU API Support

### Task 5: Add MinerU types to types.rs

**Files:**
- Modify: `backend/libs/http-io/src/types.rs`

**Step 1: Add MinerU type definitions**

Append to `types.rs`:

```rust
[已省略 43 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：// ── MinerU API types ─────────────────────────────────────────────────
```

**Step 2: Verify compilation**

```bash
cd backend/libs/http-io && cargo check
```

**Step 3: Commit**

```bash
git add backend/libs/http-io/src/types.rs
git commit -m "feat: add MinerU API type definitions"
```

---

### Task 6: Implement MinerU client module (mineru.rs)

**Files:**
- Create: `backend/libs/http-io/src/mineru.rs`
- Modify: `backend/libs/http-io/src/lib.rs`

**Step 1: Write failing tests for MinerU module**

Create `backend/libs/http-io/src/mineru.rs` with tests first:

```rust
[已省略 258 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use crate::client::HttpClient;
```

**Step 2: Run tests to verify they fail**

```bash
cd backend/libs/http-io && cargo test --lib mineru
```

Expected: compilation errors because `HttpClient` doesn't have `post_json` / `get_json_with_auth` methods yet.

**Step 3: Add post_json and get_json_with_auth methods to client.rs**

Modify `backend/libs/http-io/src/client.rs` — add two new methods to `HttpClient`:

```rust
[已省略 39 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：/// POST JSON with optional Authorization header.
```

**Step 4: Register mineru module in lib.rs**

Add `pub mod mineru;` to `backend/libs/http-io/src/lib.rs`:

```rust
pub mod client;
pub mod error;
pub mod mineru;
pub mod providers;
pub mod py;
pub mod scraper;
pub mod types;
```

**Step 5: Run tests**

```bash
cd backend/libs/http-io && cargo test --lib mineru
```

Expected: all 4 tests pass.

**Step 6: Commit**

```bash
git add backend/libs/http-io/src/mineru.rs backend/libs/http-io/src/client.rs backend/libs/http-io/src/lib.rs
git commit -m "feat: add MinerU API client module with request builders and tests"
```

---

### Task 7: Expose MinerU functions to Python via py.rs

**Files:**
- Modify: `backend/libs/http-io/src/py.rs`
- Modify: `backend/libs/rust-io/src/lib.rs`

**Step 1: Add MinerU Python functions to py.rs**

Append to `backend/libs/http-io/src/py.rs`:

```rust
[已省略 164 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：// ── MinerU API functions ──────────────────────────────────────────────
```

**Step 2: Register MinerU functions in rust-io facade**

Modify `backend/libs/rust-io/src/lib.rs` — add MinerU function registrations to the `http` submodule:

```rust
http.add_function(wrap_pyfunction!(http_io::py::mineru_create_task, &http)?)?;
http.add_function(wrap_pyfunction!(http_io::py::mineru_get_result, &http)?)?;
http.add_function(wrap_pyfunction!(http_io::py::mineru_batch_submit, &http)?)?;
http.add_function(wrap_pyfunction!(http_io::py::mineru_batch_result, &http)?)?;
```

**Step 3: Verify compilation**

```bash
cd backend/libs/rust-io && cargo check
```

**Step 4: Commit**

```bash
git add backend/libs/http-io/src/py.rs backend/libs/rust-io/src/lib.rs
git commit -m "feat: expose MinerU API functions to Python via rust_io.http facade"
```

---

### Task 8: Build the extension and run full tests

**Files:**
- Test: all existing tests should still pass

**Step 1: Build the PyO3 extension**

```bash
cd backend && uv run maturin develop --release -m libs/rust-io/Cargo.toml
```

**Step 2: Run Rust tests for http-io**

```bash
cd backend/libs/http-io && cargo test
```

Expected: all tests pass (existing provider tests + new MinerU builder tests).

**Step 3: Run Python tests**

```bash
cd backend && uv run pytest tests/core/ingest_and_digitize_data/document_acquisition/online_acquisition/test_gateway.py -v
```

**Step 4: Verify Python import works**

```bash
cd backend && uv run python -c "import rust_io.http; print(dir(rust_io.http))"
```

Expected: output includes `fetch_one`, `fetch_multi`, `scrape_web`, `scrape_html`, `extract_pdf_links`, `mineru_create_task`, `mineru_get_result`, `mineru_batch_submit`, `mineru_batch_result`.

**Step 5: Commit (if any fixups needed)**

```bash
git add -A && git commit -m "chore: build extension and verify all tests pass"
```

---

### Task 9: Update AGENTS.md documentation

**Files:**
- Modify: `AGENTS.md`

**Step 1: Update Rust Native Extensions table**

Find the table that lists `literature-io` and update:

```markdown
| `http-io` | `rust_io.http` | Literature search/download via providers + MinerU document parsing API. Same provider set as rust-io, newer architecture. |
```

**Step 2: Commit**

```bash
git add AGENTS.md
git commit -m "docs: update AGENTS.md to reflect http-io rename and MinerU support"
```

---

## Verification Checklist

After all tasks:

- [ ] `backend/libs/http-io/` exists, `backend/libs/literature-io/` does not
- [ ] `cargo test` passes in `http-io` (all existing + MinerU tests)
- [ ] `cargo check` passes in `rust-io`
- [ ] `maturin develop --release` builds successfully
- [ ] `import rust_io.http` works in Python
- [ ] `rust_io.http.mineru_create_task` is callable
- [ ] `import rust_io.literature` raises ImportError (old name gone)
- [ ] Python gateway tests pass with updated imports
- [ ] No references to `literature-io` or `literature_io` remain in source code (only in docs/archive/)
