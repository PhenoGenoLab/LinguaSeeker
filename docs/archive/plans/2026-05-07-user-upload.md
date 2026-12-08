# User Upload Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement file upload module at `src/core/ingest_and_digitize_data/user_upload/` supporting PDF upload with file validation, hash computation, and local filesystem storage. I/O heavy operations delegated to `libs/files-io/` (Rust PyO3).

**Architecture:** Three-layer design: `contracts.py` (data types) -> `service.py` (business logic) -> `workflow.py` (public entry point). Rust `files-io` handles file I/O (write, hash, validate). Python layer orchestrates. Local filesystem storage with temp directory. No API routes, no DB, no Celery — pure module with callable interface.

**Tech Stack:** Python 3.12, FastAPI (UploadFile type only), Pydantic, Rust/PyO3 (`files-io`), `loguru`

---

## Task 1: Add file I/O functions to `files-io` (Rust)

**Files:**
- Modify: `libs/files-io/Cargo.toml`
- Modify: `libs/files-io/src/lib.rs`

**Step 1: Write Rust functions for file I/O**

Add dependencies to `Cargo.toml` and implement three functions in `lib.rs`:
- `compute_sha256(file_path: &str) -> PyResult<String>` — compute SHA-256 hash of a file
- `write_file(file_path: &str, data: &[u8]) -> PyResult<()>` — write bytes to file
- `validate_pdf_magic(data: &[u8]) -> PyResult<bool>` — check if bytes start with `%PDF`

```toml
# Cargo.toml additions
[dependencies]
pyo3 = { version = "0.28.2", features = ["extension-module"] }
sha2 = "0.10"
```

```rust
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：// lib.rs
```

**Step 2: Build and verify**

```bash
cd libs/files-io
maturin develop --release
python -c "import files_io; print(files_io.validate_pdf_magic(b'%PDF-1.4'))"
```

Expected: `True`

**Step 3: Commit**

```bash
git add libs/files-io/Cargo.toml libs/files-io/src/lib.rs
git commit -m "feat(files-io): add compute_sha256, write_file, validate_pdf_magic"
```

---

## Task 2: Create contracts (data types)

**Files:**
- Create: `src/core/ingest_and_digitize_data/user_upload/__init__.py`
- Create: `src/core/ingest_and_digitize_data/user_upload/contracts.py`

**Step 1: Write the contracts**

```python
[已省略 53 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# contracts.py
```

**Step 2: Verify imports**

```bash
cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend
python -c "from src.core.ingest_and_digitize_data.user_upload.contracts import UploadResult; print('OK')"
```

Expected: `OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/user_upload/__init__.py src/core/ingest_and_digitize_data/user_upload/contracts.py
git commit -m "feat(user-upload): add contracts with UploadedFile, StoredFile, UploadResult"
```

---

## Task 3: Create file validation service

**Files:**
- Create: `src/core/ingest_and_digitize_data/user_upload/service.py`

**Step 1: Write failing test**

```bash
mkdir -p tests/core/ingest_and_digitize_data/user_upload
touch tests/core/ingest_and_digitize_data/user_upload/__init__.py
```

```python
[已省略 50 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# tests/core/ingest_and_digitize_data/user_upload/test_service.py
```

**Step 2: Run test to verify it fails**

```bash
cd /data/[redacted-user]/Projects/01_ACMG_Lingua/backend
uv run pytest tests/core/ingest_and_digitize_data/user_upload/test_service.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'src.core.ingest_and_digitize_data.user_upload.service'`

**Step 3: Implement validate_upload**

```python
[已省略 123 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# src/core/ingest_and_digitize_data/user_upload/service.py
```

**Step 4: Run tests to verify they pass**

```bash
uv run pytest tests/core/ingest_and_digitize_data/user_upload/test_service.py -v
```

Expected: All PASS

**Step 5: Commit**

```bash
git add src/core/ingest_and_digitize_data/user_upload/service.py tests/core/ingest_and_digitize_data/user_upload/
git commit -m "feat(user-upload): add validate_upload and store_file service"
```

---

## Task 4: Create workflow (public entry point)

**Files:**
- Create: `src/core/ingest_and_digitize_data/user_upload/workflow.py`

**Step 1: Write failing test**

```python
[已省略 72 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# tests/core/ingest_and_digitize_data/user_upload/test_workflow.py
```

**Step 2: Run test to verify it fails**

```bash
uv run pytest tests/core/ingest_and_digitize_data/user_upload/test_workflow.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'src.core.ingest_and_digitize_data.user_upload.workflow'`

**Step 3: Implement workflow**

```python
[已省略 52 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# src/core/ingest_and_digitize_data/user_upload/workflow.py
```

**Step 4: Run all tests**

```bash
uv run pytest tests/core/ingest_and_digitize_data/user_upload/ -v
```

Expected: All PASS

**Step 5: Commit**

```bash
git add src/core/ingest_and_digitize_data/user_upload/workflow.py tests/core/ingest_and_digitize_data/user_upload/test_workflow.py
git commit -m "feat(user-upload): add workflow entry point with upload_file"
```

---

## Task 5: Add PDF magic validation to service (uses files_io)

**Files:**
- Modify: `src/core/ingest_and_digitize_data/user_upload/service.py`
- Modify: `tests/core/ingest_and_digitize_data/user_upload/test_service.py`

**Step 1: Add failing test for PDF magic validation**

```python
# Add to test_service.py
    def test_pdf_without_magic_bytes_rejected(self):
        uf = UploadedFile(
            filename="fake.pdf",
            content=b"not a real pdf file",
            content_type="application/pdf",
        )
        errors = validate_upload(uf)
        assert any("pdf" in e.lower() or "invalid" in e.lower() for e in errors)
```

**Step 2: Run test to verify it fails**

```bash
uv run pytest tests/core/ingest_and_digitize_data/user_upload/test_service.py::TestValidateUpload::test_pdf_without_magic_bytes_rejected -v
```

Expected: FAIL — `AssertionError`

**Step 3: Add PDF magic validation to service**

In `validate_upload`, add after extension check:

```python
    # Validate PDF magic bytes
    if ext == ".pdf":
        if files_io is not None:
            if not files_io.validate_pdf_magic(file.content):
                errors.append("Invalid PDF: missing %PDF magic bytes")
        elif not file.content[:4] == b"%PDF":
            errors.append("Invalid PDF: missing %PDF magic bytes")
```

**Step 4: Run tests**

```bash
uv run pytest tests/core/ingest_and_digitize_data/user_upload/ -v
```

Expected: All PASS

**Step 5: Commit**

```bash
git add src/core/ingest_and_digitize_data/user_upload/service.py tests/core/ingest_and_digitize_data/user_upload/test_service.py
git commit -m "feat(user-upload): add PDF magic byte validation via files_io"
```

---

## Task 6: Update `__init__.py` with public API

**Files:**
- Modify: `src/core/ingest_and_digitize_data/user_upload/__init__.py`

**Step 1: Export public interface**

```python
# src/core/ingest_and_digitize_data/user_upload/__init__.py
"""User file upload module."""

from .contracts import UploadResult, UploadedFile, StoredFile
from .workflow import upload_file
from .service import validate_upload, store_file

__all__ = [
    "UploadResult",
    "UploadedFile",
    "StoredFile",
    "upload_file",
    "validate_upload",
    "store_file",
]
```

**Step 2: Verify imports**

```bash
python -c "from src.core.ingest_and_digitize_data.user_upload import upload_file, UploadResult; print('OK')"
```

Expected: `OK`

**Step 3: Commit**

```bash
git add src/core/ingest_and_digitize_data/user_upload/__init__.py
git commit -m "feat(user-upload): export public API from __init__"
```

---

## Task 7: Final integration test

**Files:**
- Create: `tests/core/ingest_and_digitize_data/user_upload/test_integration.py`

**Step 1: Write integration test**

```python
[已省略 45 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# tests/core/ingest_and_digitize_data/user_upload/test_integration.py
```

**Step 2: Run all tests**

```bash
uv run pytest tests/core/ingest_and_digitize_data/user_upload/ -v
```

Expected: All PASS

**Step 3: Commit**

```bash
git add tests/core/ingest_and_digitize_data/user_upload/test_integration.py
git commit -m "test(user-upload): add integration tests for full upload flow"
```

---

## Final Verification

```bash
# Run all user_upload tests
uv run pytest tests/core/ingest_and_digitize_data/user_upload/ -v

# Lint
uv run ruff check src/core/ingest_and_digitize_data/user_upload/

# Verify module structure
find src/core/ingest_and_digitize_data/user_upload/ -type f -name "*.py"
```

Expected structure:
```
src/core/ingest_and_digitize_data/user_upload/
    __init__.py
    contracts.py
    service.py
    workflow.py
```

---

## Summary

| Task | What | Rust/Python |
|------|------|-------------|
| 1 | `files-io` I/O functions | Rust |
| 2 | Contracts (data types) | Python |
| 3 | Validation + storage service | Python (calls Rust) |
| 4 | Workflow entry point | Python |
| 5 | PDF magic validation | Python (calls Rust) |
| 6 | Public API exports | Python |
| 7 | Integration tests | Python |
