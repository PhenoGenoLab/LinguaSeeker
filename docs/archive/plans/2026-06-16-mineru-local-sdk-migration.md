# MinerU Local Parser: Switch to MinerU SDK API Server

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the manual PDF-to-image-to-VLM pipeline in `MinerULocalParser` with calls to a locally deployed MinerU API server (`mineru` package), which accepts PDF directly and returns structured markdown + content_list + images.

**Architecture:** The MinerU `mineru` package (v3.3+) ships a built-in FastAPI server (`mineru-api-server`) that handles the full PDF parsing pipeline internally (layout detection, VLM inference with windowed batching, table structure recognition, formula OCR, reading order). Our `MinerULocalParser` becomes a thin HTTP client that uploads a PDF to `POST /file_parse` and maps the JSON response (`md_content`, `content_list`, `images`) back to our existing `ParseResult` contract. The model-server's VLM endpoint (which manually loads MinerU2.5-Pro via vllm + MinerUClient) is removed since the MinerU API server now owns model lifecycle.

**Tech Stack:** `mineru` package (v3.3+, includes `mineru-api-server` CLI), `httpx` (already a dependency), FastAPI (MinerU's built-in server), pytest

---

## Background: MinerU API Server Protocol

The MinerU API server (started via `mineru-api-server` or `python -m mineru.cli.fast_api`) exposes:

| Endpoint | Method | Purpose |
|---|---|---|
| `/file_parse` | POST | Synchronous: upload PDF, wait for result, return JSON or zip |
| `/tasks` | POST | Async: upload files, return task_id immediately |
| `/tasks/{task_id}` | GET | Poll task status |
| `/tasks/{task_id}/result` | GET | Download completed result (JSON or zip) |
| `/health` | GET | Health check |

**`POST /file_parse` response (JSON mode):**
```json
{
  "task_id": "abc123",
  "status": "completed",
  "backend": "vlm",
  "version": "3.3.1",
  "results": {
    "document.pdf": {
      "md_content": "# Full markdown...",
      "content_list": [
        {"type": "text", "text": "...", "page_idx": 0, "bbox": [...]},
        {"type": "table", "img_path": "...", "table_body": "<html>...</html>", "page_idx": 1},
        {"type": "image", "img_path": "images/fig1.jpg", "page_idx": 0}
      ],
      "images": {
        "fig1.jpg": "data:image/jpeg;base64,/9j/4AAQ..."
      }
    }
  }
}
```

**Form parameters for `/file_parse`:**
- `file` — multipart file upload
- `backend` — `"vlm"` | `"pipeline"` | `"hybrid"` (default: `"vlm"`)
- `return_content_list` — `"true"` to include structured blocks
- `return_images` — `"true"` to include base64 images
- `return_md` — `"true"` to include markdown (default: true)
- `language` — `"ch"` | `"en"` etc.

---

## Task 1: Rewrite `MinerULocalParser` to Call MinerU API Server

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/local/parser.py`
- Delete: `backend/src/core/ingest_and_digitize_data/parse_document/local/helpers.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_mineru_local_parser.py`

**Step 1: Write failing tests for the new `MinerULocalParser`**

Replace the entire test file. The new parser no longer does PDF-to-image conversion or calls a VLM endpoint. Instead it uploads a PDF to the MinerU API server's `/file_parse` endpoint and maps the response.

```python
[已省略 216 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for MinerULocalParser (MinerU API server client)."""
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_mineru_local_parser.py -v`
Expected: FAIL — `MinerULocalParser` constructor signature doesn't match, `_build_result_from_response` doesn't exist.

**Step 3: Rewrite `MinerULocalParser`**

Replace `backend/src/core/ingest_and_digitize_data/parse_document/local/parser.py`:

```python
[已省略 172 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Local MinerU parser — HTTP client for the MinerU API server."""
```

**Step 4: Delete `helpers.py`**

The `pdf_to_images` and `image_to_base64` helpers are no longer needed — the MinerU API server handles PDF rendering internally.

Run: `rm backend/src/core/ingest_and_digitize_data/parse_document/local/helpers.py`

**Step 5: Run tests to verify they pass**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_mineru_local_parser.py -v`
Expected: All PASS.

**Step 6: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/local/parser.py
git rm backend/src/core/ingest_and_digitize_data/parse_document/local/helpers.py
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_mineru_local_parser.py
git commit -m "feat(parse-document): rewrite MinerULocalParser to use MinerU API server

Replace manual PDF-to-image-to-VLM pipeline with HTTP client calls
to the MinerU API server (/file_parse endpoint). The MinerU server
handles PDF rendering, layout detection, and VLM inference internally."
```

---

## Task 2: Update Config — Replace `model_server_url` / `model_id` / `dpi` with `api_url`

**Files:**
- Modify: `backend/src/core/config.py` (ParseDocumentConfig class)
- Modify: `backend/config/defaults/main.yaml`
- Modify: `backend/config/environments/development.yaml`
- Test: `backend/tests/core/test_parse_document_config.py`

**Step 1: Update the config test**

```python
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for parse document configuration."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/test_parse_document_config.py -v`
Expected: FAIL — `mineru_local_api_url` attribute doesn't exist.

**Step 3: Update `ParseDocumentConfig` in `config.py`**

In `backend/src/core/config.py`, replace the `ParseDocumentConfig` class fields:

Remove:
```python
mineru_local_model_server_url: str = "http://localhost:8001"
mineru_local_model_id: str = "opendatalab/MinerU2.5-Pro-2604-1.2B"
mineru_local_timeout: float = 120.0
mineru_local_dpi: int = 200
```

Replace with:
```python
mineru_local_api_url: str = "http://localhost:8000"
mineru_local_timeout: float = 600.0
mineru_local_backend: str = "vlm"
```

**Step 4: Update `backend/config/defaults/main.yaml`**

Replace:
```yaml
mineru:
  max_file_size_mb: 100
  remote_poll_interval: 2.0
  remote_max_poll_attempts: 150
  local_model_server_url: "http://localhost:8001"
  local_model_id: "opendatalab/MinerU2.5-Pro-2604-1.2B"
  local_timeout: 120.0
  local_dpi: 200
```

With:
```yaml
mineru:
  max_file_size_mb: 100
  remote_poll_interval: 2.0
  remote_max_poll_attempts: 150
  local_api_url: "http://localhost:8000"
  local_timeout: 600.0
  local_backend: "vlm"
```

**Step 5: Update `backend/config/environments/development.yaml`**

Remove `doc_parse_model_id` line (no longer needed for model-server). Update any `mineru_local_*` keys to match the new names.

**Step 6: Run tests**

Run: `cd backend && uv run pytest tests/core/test_parse_document_config.py -v`
Expected: All PASS.

**Step 7: Commit**

```bash
git add backend/src/core/config.py backend/config/defaults/main.yaml backend/config/environments/development.yaml
git add backend/tests/core/test_parse_document_config.py
git commit -m "refactor(config): replace model_server_url/model_id/dpi with MinerU API server config"
```

---

## Task 3: Update Wiring — `__init__.py` and `wiring.py`

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/__init__.py`
- Modify: `backend/src/api/wiring.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_init.py`
- Test: `backend/tests/api/test_wiring_config.py`

**Step 1: Update the `__init__.py` factory**

In `create_parse_service()`, replace:
```python
local = MinerULocalParser(
    model_server_url=config.mineru_local_model_server_url,
    model_id=config.mineru_local_model_id,
    timeout=config.mineru_local_timeout,
    dpi=config.mineru_local_dpi,
)
```

With:
```python
local = MinerULocalParser(
    api_url=config.mineru_local_api_url,
    timeout=config.mineru_local_timeout,
    backend=config.mineru_local_backend,
)
```

**Step 2: Update `wiring.py`**

In `wire_dependencies()`, replace:
```python
local_parser = MinerULocalParser(
    model_server_url=pd_cfg.mineru_local_model_server_url,
    model_id=pd_cfg.mineru_local_model_id,
    timeout=pd_cfg.mineru_local_timeout,
    dpi=pd_cfg.mineru_local_dpi,
)
```

With:
```python
local_parser = MinerULocalParser(
    api_url=pd_cfg.mineru_local_api_url,
    timeout=pd_cfg.mineru_local_timeout,
    backend=pd_cfg.mineru_local_backend,
)
```

**Step 3: Update `test_init.py`**

Replace the mock config attributes:
```python
mock_cfg.return_value.parse_document.mineru_local_model_server_url = "http://localhost:8001"
mock_cfg.return_value.parse_document.mineru_local_model_id = "test-model"
mock_cfg.return_value.parse_document.mineru_local_timeout = 120.0
mock_cfg.return_value.parse_document.mineru_local_dpi = 200
```

With:
```python
mock_cfg.return_value.parse_document.mineru_local_api_url = "http://localhost:8000"
mock_cfg.return_value.parse_document.mineru_local_timeout = 600.0
mock_cfg.return_value.parse_document.mineru_local_backend = "vlm"
```

Also update `test_create_parse_service_with_config`:
```python
config = ParseDocumentConfig(
    mineru_remote_api_token="custom-token",
    mineru_local_api_url="http://mineru:30000",
)
```

**Step 4: Run tests**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_init.py tests/api/test_wiring_config.py -v`
Expected: All PASS.

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/__init__.py
git add backend/src/api/wiring.py
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_init.py
git commit -m "refactor(wiring): update MinerULocalParser instantiation for new API server config"
```

---

## Task 4: Remove VLM Service from Model Server

**Files:**
- Delete: `services/model-server/app/domain/vlm.py`
- Delete: `services/model-server/app/api/vlm.py`
- Delete: `services/model-server/app/models/schemas.py` (VLM schemas only — check if other schemas exist)
- Delete: `services/model-server/tests/test_vlm_api.py`
- Delete: `services/model-server/tests/test_vlm_no_unload.py`
- Delete: `services/model-server/tests/test_vlm_schemas.py`
- Delete: `services/model-server/tests/test_vlm_service.py`
- Modify: `services/model-server/main.py`
- Modify: `services/model-server/app/config.py`
- Modify: `services/model-server/pyproject.toml`
- Modify: `services/model-server/tests/conftest.py`

**Step 1: Remove VLM references from `main.py`**

Remove all VLM-related imports, instantiation, binding, and health check registration. The model server becomes Embedding + Rerank only.

Remove:
```python
from app.domain.vlm import VLMService
# ...
_vlm_svc = VLMService(...) if cfg.doc_parse_model_id else None
# ...
if _vlm_svc:
    vlm.bind(_vlm_svc)
# ...
**({"vlm": _vlm_svc} if _vlm_svc else {}),
# ...
if _vlm_svc is not None:
    _vlm_svc.unload()
# ...
if _vlm_svc:
    app.include_router(vlm.router)
# ...
logger.info("  VLM       : {id}", id=cfg.doc_parse_model_id or "(not configured)")
```

**Step 2: Remove VLM config from `config.py`**

Remove:
```python
doc_parse_model_id: str = ""
doc_parse_image_analysis: bool = False
doc_parse_gpu_memory_utilization: float = 0.9
```

**Step 3: Remove VLM dependencies from `pyproject.toml`**

Remove:
```
"vllm>=0.8.0",
"mineru_vl_utils",
```

Note: Keep `pillow` if used by other services (embedding/rerank). Remove only if VLM was the sole consumer.

**Step 4: Delete VLM source and test files**

```bash
rm services/model-server/app/domain/vlm.py
rm services/model-server/app/api/vlm.py
rm services/model-server/tests/test_vlm_api.py
rm services/model-server/tests/test_vlm_no_unload.py
rm services/model-server/tests/test_vlm_schemas.py
rm services/model-server/tests/test_vlm_service.py
```

Check if `services/model-server/app/models/schemas.py` contains only VLM schemas. If so, delete it. If it also has embedding/rerank schemas, keep it and remove only VLM classes.

**Step 5: Update `conftest.py`**

Remove any VLM-related fixtures from `services/model-server/tests/conftest.py`.

**Step 6: Run model-server tests**

Run: `cd services/model-server && uv run pytest -v`
Expected: All remaining tests PASS. No VLM import errors.

**Step 7: Commit**

```bash
git add -A services/model-server/
git commit -m "refactor(model-server): remove VLM service (replaced by MinerU API server)

The MinerU 2.5 Pro model is now served by the standalone mineru-api-server
from the mineru package. The model-server no longer needs vllm or
mineru_vl_utils dependencies."
```

---

## Task 5: Update Remaining Tests and Fix Broken References

**Files:**
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_local_parser.py`
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_orchestrator.py` (if it references old config keys)
- Modify: `backend/tests/api/test_pipeline_upload_limit.py` (if it references old config keys)
- Modify: Any other test that references `mineru_local_model_server_url`, `mineru_local_model_id`, `mineru_local_dpi`

**Step 1: Search for all references to removed config keys**

Run: `cd backend && grep -rn "mineru_local_model_server_url\|mineru_local_model_id\|mineru_local_dpi\|model_server_url\|model_id.*MinerU" tests/ src/`

**Step 2: Update `test_local_parser.py`**

Replace the entire file since the old tests test constructor params that no longer exist:

```python
[已省略 28 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for local parser module."""
```

**Step 3: Fix any other broken references found in Step 1**

Update each file to use the new config key names.

**Step 4: Run full backend test suite**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/ tests/api/ tests/core/test_parse_document_config.py -v`
Expected: All PASS.

**Step 5: Commit**

```bash
git add backend/tests/
git commit -m "test(parse-document): update tests for MinerU API server config"
```

---

## Task 6: Add MinerU API Server Deployment Config

**Files:**
- Create: `deploy/ansible/roles/mineru-api/README.md` (deployment instructions)

**Step 1: Document how to start the MinerU API server**

The MinerU API server is started via the `mineru` package CLI:

```bash
# Install mineru with VLM backend
uv pip install "mineru[vlm]"

# Download models (first time)
mineru-models-download

# Start API server
mineru-api-server --host 0.0.0.0 --port 8000

# Or with custom GPU memory utilization
MINERU_GPU_MEMORY_UTILIZATION=0.85 mineru-api-server --port 8000
```

Key environment variables:
- `MINERU_MODEL_SOURCE` — `"huggingface"` (default) or `"modelscope"` (for China mirrors)
- `MINERU_GPU_MEMORY_UTILIZATION` — GPU memory fraction (default: 0.9)
- `MINERU_PROCESSING_WINDOW_SIZE` — Pages per VLM batch window (default: 64)

**Step 2: Commit**

```bash
git add deploy/
git commit -m "docs(deploy): add MinerU API server deployment instructions"
```

---

## Task 7: Verify End-to-End Integration

**Step 1: Start the MinerU API server**

```bash
# In a separate terminal
cd backend && uv run mineru-api-server --port 8000
```

**Step 2: Start the backend dev server**

```bash
cd backend && uv run uvicorn app.main:app --reload
```

**Step 3: Test parsing a PDF through the pipeline**

Use the existing e2e test or manually upload a PDF through the API:

```bash
curl -X POST http://localhost:8000/api/v1/pipeline/upload \
  -F "files=@test_paper.pdf"
```

Verify:
- The pipeline uses `mineru-local` parser (check logs)
- The output markdown is well-formatted
- Content blocks include structured data (text, tables, images)
- Images are saved correctly

**Step 4: Run the full test suite one more time**

```bash
cd backend && uv run pytest tests/ -v --tb=short
```

Expected: All tests pass.

**Step 5: Final commit (if any fixes needed)**

```bash
git add -A
git commit -m "fix: resolve integration issues from MinerU API server migration"
```

---

## Summary of Changes

| Area | Before | After |
|---|---|---|
| `MinerULocalParser` | PDF→images (PyMuPDF) → base64 → POST to model-server `/v1/chat/completions` → parse VLM response | POST PDF to MinerU API `/file_parse` → map JSON response to ParseResult |
| Config keys | `mineru_local_model_server_url`, `mineru_local_model_id`, `mineru_local_dpi` | `mineru_local_api_url`, `mineru_local_backend` |
| Model server VLM | vllm + MinerUClient + MinerULogitsProcessor | Removed entirely |
| Model server deps | `vllm`, `mineru_vl_utils` | Removed |
| Model lifecycle | Manual in VLMService._load() | MinerU API server manages internally |
| PDF rendering | PyMuPDF (fitz) in helpers.py | MinerU API server handles internally |
| helpers.py | `pdf_to_images()`, `image_to_base64()` | Deleted |
