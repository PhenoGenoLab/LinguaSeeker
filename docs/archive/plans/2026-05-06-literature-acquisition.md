# Literature Acquisition Module Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a layered, modular literature acquisition module that delegates HTTP I/O to `rust_io.literature` and keeps business logic in Python.

**Architecture:** Three-layer design — Contracts (data types) → Gateway (I/O bridge + normalization) → Workflow (orchestration + fallback chains). The `rust_io` native extension handles all HTTP/network I/O (crossref, doaj, europepmc, jstage, openalex, pmc, unpaywall). Python handles routing logic, result normalization, DOI fallback probing, and multilingual search orchestration.

**Tech Stack:** Python 3.12, Pydantic v2, `rust_io` (PyO3 native extension), httpx (for DOI fallback HTML parsing only).

---

## Module Structure

```
src/core/ingest_and_digitize_data/literature_acquisition/
├── __init__.py              # Public API exports
├── contracts.py             # Request/Response/Item data types (Pydantic)
├── normalizers.py           # Per-provider result normalization
├── gateway.py               # Unified gateway wrapping rust_io.literature
├── doi_fallback.py          # DOI landing page probe + PDF download
├── pubmed_service.py        # PubMed esearch/esummary/efetch integration
├── search_service.py        # Multilingual provider planning + search
└── workflow.py              # Top-level entry point
```

## Layer Diagram

```
workflow.py (orchestration, fallback chains)
    ├── gateway.py (dispatches to rust_io.literature, normalizes)
    ├── doi_fallback.py (DOI probe, HTML PDF extraction)
    ├── pubmed_service.py (PubMed XML API)
    └── search_service.py (language-based provider planning)
        └── contracts.py + normalizers.py (data layer)
```

---

### Task 1: Contracts — Data Types

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/__init__.py`
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/contracts.py`

**Step 1: Create `__init__.py`**

```python
"""Literature acquisition module — layered architecture."""
```

**Step 2: Create `contracts.py` with all data types**

```python
[已省略 145 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Pure data types for literature acquisition."""
```

**Step 3: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.contracts import LiteratureRequest, LiteratureResponse; print('OK')"`
Expected: `OK`

**Step 4: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/__init__.py src/core/ingest_and_digitize_data/literature_acquisition/contracts.py
git commit -m "feat(literature): add contracts module with request/response types"
```

---

### Task 2: Normalizers — Provider-Specific Result Normalization

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/normalizers.py`

**Step 1: Create `normalizers.py`**

Port from `.old_version/src/domain/literature/unified/normalizers.py`. Each provider has a dedicated normalizer function that converts raw API response dicts into `LiteratureItem`.

```python
[已省略 388 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Per-provider normalization to LiteratureItem."""
```

**Step 2: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.normalizers import normalize_items, NORMALIZER_MAP; print(f'{len(NORMALIZER_MAP)} normalizers loaded')"`
Expected: `7 normalizers loaded`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/normalizers.py
git commit -m "feat(literature): add per-provider normalizers for 7 API providers"
```

---

### Task 3: Gateway — Bridge rust_io.literature to Python

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/gateway.py`

**Step 1: Create `gateway.py`**

This module wraps `rust_io.literature.fetch_one()` and normalizes results. It replaces the old version's `api_gateway.py` which used Python httpx for HTTP calls.

```python
[已省略 145 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Unified gateway — delegates HTTP I/O to rust_io.literature."""
```

**Step 2: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.gateway import call_provider, search_provider; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/gateway.py
git commit -m "feat(literature): add gateway module bridging rust_io to Python"
```

---

### Task 4: DOI Fallback — Landing Page Probe

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/doi_fallback.py`

**Step 1: Create `doi_fallback.py`**

Port from `.old_version/src/domain/literature/doi_fallback.py`. Uses httpx for DOI resolution and HTML PDF link extraction — this is the one place where Python-side HTTP is acceptable (complex HTML parsing with BeautifulSoup).

```python
[已省略 165 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""DOI landing page probe and PDF download fallback."""
```

**Step 2: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.doi_fallback import probe_doi_landing_page, doi_fallback_download; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/doi_fallback.py
git commit -m "feat(literature): add DOI fallback with landing page probe"
```

---

### Task 5: PubMed Service — XML API Integration

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/pubmed_service.py`

**Step 1: Create `pubmed_service.py`**

Port from `.old_version/src/domain/literature/pubmed_service.py`. Uses httpx for PubMed's XML API (esearch, esummary, efetch) — this is complex XML parsing that stays in Python for now.

```python
[已省略 160 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""PubMed esearch/esummary/efetch integration."""
```

**Step 2: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.pubmed_service import PubMedService, get_pubmed_service; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/pubmed_service.py
git commit -m "feat(literature): add PubMed service with esearch/efetch integration"
```

---

### Task 6: Search Service — Multilingual Provider Planning

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/search_service.py`

**Step 1: Create `search_service.py`**

Port from `.old_version/src/domain/literature/unified/search_service.py`. Provides language-based provider routing and candidate deduplication.

```python
[已省略 221 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Multilingual provider planning and search orchestration."""
```

**Step 2: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.search_service import build_provider_plan, LANG_PROVIDER_MATRIX; print(f'{len(LANG_PROVIDER_MATRIX)} language plans')"`
Expected: `4 language plans`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/search_service.py
git commit -m "feat(literature): add multilingual search service with provider planning"
```

---

### Task 7: Workflow — Top-Level Entry Point

**Files:**
- Create: `src/core/ingest_and_digitize_data/literature_acquisition/workflow.py`

**Step 1: Create `workflow.py`**

Port from `.old_version/src/domain/literature/unified/workflow.py`. This is the main orchestrator that chains API providers with fallback logic.

```python
[已省略 288 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Top-level literature workflow — orchestrates providers with fallback chains."""
```

**Step 2: Verify import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition.workflow import literature_workflow; print('OK')"`
Expected: `OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/workflow.py
git commit -m "feat(literature): add unified workflow with provider fallback chains"
```

---

### Task 8: Module Public API

**Files:**
- Modify: `src/core/ingest_and_digitize_data/literature_acquisition/__init__.py`

**Step 1: Update `__init__.py` with public exports**

```python
[已省略 42 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Literature acquisition module — layered architecture."""
```

**Step 2: Verify full module import**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run python -c "from src.core.ingest_and_digitize_data.literature_acquisition import literature_workflow, search_multilingual, get_pubmed_service; print('All exports OK')"`
Expected: `All exports OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/literature_acquisition/__init__.py
git commit -m "feat(literature): add public API exports for literature acquisition module"
```

---

### Task 9: Unit Tests — Contracts and Normalizers

**Files:**
- Create: `tests/core/ingest_and_digitize_data/literature_acquisition/__init__.py`
- Create: `tests/core/ingest_and_digitize_data/literature_acquisition/test_contracts.py`
- Create: `tests/core/ingest_and_digitize_data/literature_acquisition/test_normalizers.py`

**Step 1: Create test directories**

```bash
mkdir -p tests/core/ingest_and_digitize_data/literature_acquisition
touch tests/core/ingest_and_digitize_data/literature_acquisition/__init__.py
```

**Step 2: Create `test_contracts.py`**

```python
[已省略 69 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for literature acquisition contracts."""
```

**Step 3: Create `test_normalizers.py`**

```python
[已省略 126 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for provider normalizers."""
```

**Step 4: Run tests**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run pytest tests/core/ingest_and_digitize_data/literature_acquisition/ -v`
Expected: All tests PASS

**Step 5: Commit**

```bash
git add tests/core/ingest_and_digitize_data/literature_acquisition/
git commit -m "test(literature): add unit tests for contracts and normalizers"
```

---

### Task 10: Unit Tests — Gateway and Workflow

**Files:**
- Create: `tests/core/ingest_and_digitize_data/literature_acquisition/test_gateway.py`
- Create: `tests/core/ingest_and_digitize_data/literature_acquisition/test_workflow.py`

**Step 1: Create `test_gateway.py`**

```python
[已省略 65 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for gateway module — with mocked rust_io."""
```

**Step 2: Create `test_workflow.py`**

```python
[已省略 85 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for workflow module — with mocked gateway."""
```

**Step 3: Run tests**

Run: `cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend && uv run pytest tests/core/ingest_and_digitize_data/literature_acquisition/ -v`
Expected: All tests PASS

**Step 4: Commit**

```bash
git add tests/core/ingest_and_digitize_data/literature_acquisition/test_gateway.py tests/core/ingest_and_digitize_data/literature_acquisition/test_workflow.py
git commit -m "test(literature): add unit tests for gateway and workflow"
```

---

### Task 11: Progress Logging

**Files:**
- Modify: `progress.txt`

**Step 1: Log milestone**

Append to `progress.txt`:
```
[2026-05-06] literature_acquisition module: contracts, normalizers, gateway, doi_fallback, pubmed_service, search_service, workflow [completed]
```

**Step 2: Commit**

```bash
git add progress.txt
git commit -m "chore: log literature acquisition module completion in progress.txt"
```

---

## Summary

| Task | Component | I/O Boundary | Key Files |
|------|-----------|-------------|-----------|
| 1 | Contracts | — | `contracts.py` |
| 2 | Normalizers | — | `normalizers.py` |
| 3 | Gateway | `rust_io.literature` | `gateway.py` |
| 4 | DOI Fallback | httpx (HTML parsing) | `doi_fallback.py` |
| 5 | PubMed | httpx (XML API) | `pubmed_service.py` |
| 6 | Search Service | — | `search_service.py` |
| 7 | Workflow | — | `workflow.py` |
| 8 | Public API | — | `__init__.py` |
| 9 | Tests (data) | — | `test_contracts.py`, `test_normalizers.py` |
| 10 | Tests (logic) | — | `test_gateway.py`, `test_workflow.py` |
| 11 | Progress | — | `progress.txt` |

**Delegation to rust_io:**
- All 7 API provider HTTP calls (crossref, doaj, europepmc, jstage, openalex, pmc, unpaywall) → `rust_io.literature.fetch_one()`
- Web scraping → `rust_io.literature.scrape_web()`

**Stays in Python (I/O acceptable):**
- DOI landing page probe (complex HTML parsing for PDF links)
- PubMed XML API (esearch/esummary/efetch with XML parsing)
- All business logic (routing, normalization, fallback chains)
