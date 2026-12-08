# Rust I/O Literature Gateway Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a PyO3 native module (`rust_io.literature`) that replaces Python concurrent HTTP fetching with Rust reqwest + tokio. The module handles only I/O-intensive operations (HTTP requests, JSON parsing, HTML scraping) — all business logic (orchestration, fallback chains, rate limiting, file downloads) stays in Python.

**Architecture:** Rust handles: concurrent HTTP requests via reqwest+tokio, JSON response parsing, HTML scraping for static pages. Returns structured results (items, URLs, warnings) to Python via PyO3-async. Python handles: provider selection, fallback chains, rate limiting, file downloads, web scraper JS rendering (crawl4ai).

**Tech Stack:** Rust (edition 2024), PyO3 0.28 + pyo3-async 0.22, reqwest (rustls-tls, gzip, socks), tokio (rt-multi-thread), serde/serde_json, scraper, thiserror, url

---

## Module Structure

```
rust_io/                      # PyO3 top-level module
  literature/                 # Sub-module for literature I/O
    fetch_one()               # Single provider HTTP fetch
    fetch_multi()             # Concurrent multi-provider HTTP fetch
    scrape_web()              # Static HTML scraping (non-JS sites)
```

Python usage:
```python
import asyncio
from rust_io.literature import fetch_one, fetch_multi, scrape_web

# Async — returns a coroutine
result = await fetch_one("crossref", "search", {"query": "BRCA1", "limit": 5})
results = await fetch_multi(["crossref", "openalex", "europepmc"], "search", {"query": "BRCA1"})
html_result = await scrape_web("pubscholar", "search", {"query": "BRCA1"})
```

---

## Design Decisions (Confirmed)

| Decision | Choice | Reason |
|----------|--------|--------|
| Scope | HTTP + parsing only | Rust handles I/O, Python handles business logic |
| Async | pyo3-async | Python calls with `await`, Rust runs on tokio |
| Module name | `rust_io.literature` | Sub-module under general `rust_io` I/O package |
| SOCKS proxy | Yes | reqwest `socks` feature |
| Web scrapers | Static HTML only | JS-heavy sites (crawl4ai) stay in Python |
| Downloads | URLs only | Rust returns URLs, Python downloads files |
| Rate limiting | Python | Python controls request pacing |
| Response format | Match Python dataclass | `FetchResult` matches `ApiGatewayResult` fields |
| Tests | `libs/rust-io/tests/` | Rust tests + Python integration tests |

---

## Task 1: Add Dependencies

**Files:**
- Modify: `backend/libs/rust-io/Cargo.toml`

**Step 1: Update Cargo.toml**

```toml
[package]
name = "rust-io"
version = "0.1.0"
edition = "2024"
description = "High-performance I/O module for LinguaSeeker"

[lib]
name = "rust_io"
crate-type = ["cdylib", "rlib"]

[dependencies]
pyo3 = { version = "0.28.2", features = ["extension-module"] }
pyo3-async = { version = "0.22", features = ["tokio-runtime"] }
reqwest = { version = "0.12", features = ["json", "rustls-tls", "gzip", "socks"], default-features = false }
tokio = { version = "1", features = ["rt-multi-thread", "macros", "time"] }
serde = { version = "1", features = ["derive"] }
serde_json = "1"
scraper = "0.22"
thiserror = "2"
url = "2"
urlencoding = "2"
pythonize = "0.22"
```

**Step 2: Verify compilation**

Run: `cd backend/libs/rust-io && cargo check`
Expected: Compiles (unused warnings OK)

**Step 3: Commit**

```bash
git add backend/libs/rust-io/Cargo.toml
git commit -m "chore(rust-io): add reqwest, tokio, pyo3-async, scraper dependencies"
```

---

## Task 2: Define Shared Types

**Files:**
- Create: `backend/libs/rust-io/src/error.rs`
- Create: `backend/libs/rust-io/src/types.rs`

**Step 1: Create error.rs**

```rust
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use thiserror::Error;
```

**Step 2: Create types.rs — matches Python ApiGatewayResult/WebGatewayResult**

```rust
[已省略 54 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use serde::{Deserialize, Serialize};
```

**Step 3: Commit**

```bash
git add backend/libs/rust-io/src/error.rs backend/libs/rust-io/src/types.rs
git commit -m "feat(rust-io): add shared types matching Python gateway result format"
```

---

## Task 3: Build Shared HTTP Client

**Files:**
- Create: `backend/libs/rust-io/src/client.rs`

**Step 1: Implement HttpClient with retry, timeout, SOCKS proxy**

```rust
[已省略 94 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use std::time::Duration;
```

**Step 2: Verify compilation**

Run: `cd backend/libs/rust-io && cargo check`

**Step 3: Commit**

```bash
git add backend/libs/rust-io/src/client.rs
git commit -m "feat(rust-io): add HTTP client with retry, timeout, SOCKS proxy"
```

---

## Task 4: Implement Crossref Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/mod.rs`
- Create: `backend/libs/rust-io/src/providers/crossref.rs`

**Step 1: Create providers/mod.rs with trait + all provider stubs**

```rust
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：mod crossref;
```

**Step 2: Add async-trait to Cargo.toml**

```toml
async-trait = "0.1"
```

**Step 3: Create providers/crossref.rs**

Rust only fetches + parses JSON. No file downloads.

```rust
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 4: Commit**

```bash
git add backend/libs/rust-io/src/providers/mod.rs backend/libs/rust-io/src/providers/crossref.rs backend/libs/rust-io/Cargo.toml
git commit -m "feat(rust-io): add crossref provider"
```

---

## Task 5: Implement Unpaywall Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/unpaywall.rs`

**Step 1: Unpaywall — DOI lookup, returns PDF URL (no download)**

```rust
[已省略 57 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/providers/unpaywall.rs
git commit -m "feat(rust-io): add unpaywall provider (returns PDF URL, no download)"
```

---

## Task 6: Implement PMC Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/pmc.rs`

**Step 1: PMC — search by PMID/PMCID, returns items + PDF URLs**

```rust
[已省略 85 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/providers/pmc.rs
git commit -m "feat(rust-io): add PMC provider (returns PDF URLs)"
```

---

## Task 7: Implement DOAJ Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/doaj.rs`

**Step 1: DOAJ — search articles, extract links from bibjson**

```rust
[已省略 83 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/providers/doaj.rs
git commit -m "feat(rust-io): add DOAJ provider"
```

---

## Task 8: Implement OpenAlex Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/openalex.rs`

**Step 1: OpenAlex — DOI or query search, extract PDF URLs from open_access/locations**

```rust
[已省略 69 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/providers/openalex.rs
git commit -m "feat(rust-io): add OpenAlex provider"
```

---

## Task 9: Implement EuropePMC Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/europepmc.rs`

**Step 1: EuropePMC — search + fulltext XML URL**

```rust
[已省略 71 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/providers/europepmc.rs
git commit -m "feat(rust-io): add EuropePMC provider"
```

---

## Task 10: Implement JStage Provider

**Files:**
- Create: `backend/libs/rust-io/src/providers/jstage.rs`

**Step 1: JStage — search + PDF candidate URLs**

```rust
[已省略 75 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use async_trait::async_trait;
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/providers/jstage.rs
git commit -m "feat(rust-io): add JStage provider"
```

---

## Task 11: Implement HTML Web Scraper

**Files:**
- Create: `backend/libs/rust-io/src/scraper/mod.rs`

**Step 1: Static HTML scraper for 3 web providers (returns items with detail_link)**

Rust handles HTML fetching + parsing. JS-heavy scraping stays in Python (crawl4ai).

```rust
[已省略 86 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use scraper::{Html, Selector};
```

**Step 2: Commit**

```bash
git add backend/libs/rust-io/src/scraper/mod.rs
git commit -m "feat(rust-io): add static HTML web scraper for 3 providers"
```

---

## Task 12: Implement PyO3-async Bindings

**Files:**
- Create: `backend/libs/rust-io/src/py.rs`
- Modify: `backend/libs/rust-io/src/lib.rs`

**Step 1: PyO3-async module — `rust_io.literature` sub-module**

Functions return `PyResult<Bound<'_, PyAny>>` — Python calls with `await`.

```rust
[已省略 139 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use pyo3::prelude::*;
```

**Note:** The exact pyo3-async API depends on the version. The pattern above shows the intent. During implementation, verify the correct API from pyo3-async 0.22 docs. The key is:
- `fetch_one` / `fetch_multi` / `scrape_web` are `#[pyfunction]` returning `PyResult<Bound<'py, PyAny>>`
- Python calls them with `await`
- Internally uses `pyo3_asyncrtio::tokio` to bridge Rust async → Python coroutine

**Step 2: Create lib.rs with nested module**

```rust
mod error;
mod types;
mod client;
mod providers;
mod scraper;
mod py;

use pyo3::prelude::*;

#[pymodule]
fn rust_io(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let literature = PyModule::new(m.py(), "literature")?;
    literature.add_function(wrap_pyfunction!(py::fetch_one, &literature)?)?;
    literature.add_function(wrap_pyfunction!(py::fetch_multi, &literature)?)?;
    literature.add_function(wrap_pyfunction!(py::scrape_web, &literature)?)?;
    m.add_submodule(&literature)?;
    Ok(())
}
```

**Step 3: Update pyproject.toml**

```toml
[project]
name = "rust-io"
requires-python = ">=3.10"
```

**Step 4: Verify compilation**

Run: `cd backend/libs/rust-io && cargo check`

**Step 5: Commit**

```bash
git add backend/libs/rust-io/src/py.rs backend/libs/rust-io/src/lib.rs backend/libs/rust-io/pyproject.toml
git commit -m "feat(rust-io): add pyo3-async bindings as rust_io.literature sub-module"
```

---

## Task 13: Write Rust Tests

**Files:**
- Create: `backend/libs/rust-io/tests/test_types.rs`

**Step 1: Unit tests for types and client**

```rust
[已省略 47 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use rust_io::types::*;
```

**Step 2: Run tests**

Run: `cd backend/libs/rust-io && cargo test`
Expected: All pass

**Step 3: Commit**

```bash
git add backend/libs/rust-io/tests/test_types.rs
git commit -m "test(rust-io): add Rust unit tests for types and client"
```

---

## Task 14: Build and Smoke Test

**Step 1: Build with maturin**

Run: `cd backend/libs/rust-io && maturin develop --release`

**Step 2: Smoke test**

```python
import asyncio
from rust_io.literature import fetch_one, fetch_multi, scrape_web

async def main():
    r = await fetch_one("crossref", "search", {"query": "BRCA1", "limit": 3})
    print(f"crossref: success={r['success']}, items={len(r['items'])}")

    results = await fetch_multi(["crossref", "openalex"], "search", {"query": "BRCA1", "limit": 3})
    for r in results:
        print(f"  {r['provider']}: success={r['success']}, items={len(r['items'])}")

    print("OK")

asyncio.run(main())
```

**Step 3: Commit**

```bash
git commit -m "chore(rust-io): build and verify Python smoke test"
```

---

## Task 15: Python Integration Tests

**Files:**
- Create: `backend/libs/rust-io/tests/test_integration.py`

**Step 1: Tests**

```python
[已省略 32 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：import asyncio
```

**Step 2: Run**

Run: `cd backend/libs/rust-io && python -m pytest tests/test_integration.py -v`

**Step 3: Commit**

```bash
git add backend/libs/rust-io/tests/test_integration.py
git commit -m "test(rust-io): add Python integration tests"
```

---

## Summary

| Task | Description | Dependencies | Status |
|------|-------------|--------------|--------|
| 1 | Add Cargo dependencies | — | ✅ COMPLETED |
| 2 | Shared types (error, result) | 1 | ✅ COMPLETED |
| 3 | HTTP client (retry, proxy) | 2 | ✅ COMPLETED |
| 4 | Crossref provider | 3 | ✅ COMPLETED |
| 5 | Unpaywall provider | 3 | ❌ NOT IMPLEMENTED |
| 6 | PMC provider | 3 | ✅ COMPLETED |
| 7 | DOAJ provider | 3 | ❌ NOT IMPLEMENTED |
| 8 | OpenAlex provider | 3 | ✅ COMPLETED |
| 9 | EuropePMC provider | 3 | ✅ COMPLETED |
| 10 | JStage provider | 3 | ❌ NOT IMPLEMENTED |
| 11 | HTML web scraper | 3 | ✅ COMPLETED |
| 12 | PyO3-async bindings | 4-11 | ✅ COMPLETED |
| 13 | Rust tests | 12 | ❌ NOT IMPLEMENTED |
| 14 | Build + smoke test | 12 | ⚠️ PARTIAL (build artifacts exist) |
| 15 | Python integration tests | 14 | ❌ NOT IMPLEMENTED |

### Implementation Status: 9/15 tasks complete (60%)

**Source files implemented:**
- `src/lib.rs` — PyO3 module with `rust_io.literature` submodule
- `src/error.rs` — `GatewayError` enum with thiserror + PyErr conversion
- `src/types.rs` — `Action`, `Identifiers`, `FetchParams`, `FetchResult`
- `src/client.rs` — `HttpClient` with retry, timeout, gzip, SOCKS proxy
- `src/providers/mod.rs` — Provider module (4 providers: crossref, openalex, europepmc, pmc)
- `src/providers/crossref.rs` — Crossref search via `/works` API
- `src/providers/pmc.rs` — PMC search + PDF URL resolution
- `src/providers/openalex.rs` — OpenAlex search + download URLs
- `src/providers/europepmc.rs` — EuropePMC search + fulltext XML URLs
- `src/scraper.rs` — Static HTML scraper for pubscholar, cyberleninka, hans_publishers
- `src/py.rs` — PyO3 bindings for `fetch_one`, `fetch_multi`, `scrape_web`
- `Cargo.toml` — Dependencies (pyo3 0.28, pyo3-async-runtimes 0.28, reqwest 0.13, tokio, serde, scraper 0.26, thiserror 2, url, pythonize)
- `pyproject.toml` — Maturin build system config

**Missing provider implementations:**
- `src/providers/unpaywall.rs` — Unpaywall DOI lookup (Task 5)
- `src/providers/doaj.rs` — DOAJ article search (Task 7)
- `src/providers/jstage.rs` — JStage search + PDF candidates (Task 10)

**Missing test coverage:**
- `tests/test_types.rs` — Rust unit tests (Task 13)
- `tests/test_integration.py` — Python integration tests (Task 15)

**Notable deviations from plan:**
- Uses `pyo3-async-runtimes` 0.28 instead of `pyo3-async` 0.22
- Uses `reqwest` 0.13 instead of 0.12
- Uses `scraper` 0.26 instead of 0.22
- Scraper is `src/scraper.rs` (single file) instead of `src/scraper/mod.rs`
- No `async-trait` crate — providers use direct trait impls without `#[async_trait]`
