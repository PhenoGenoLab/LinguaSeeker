# files-io Module Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a PyO3 native extension (`files_io`) providing unified local + S3 file I/O, folder compress/extract, parallel batch operations, and hash-based deduplication for the LinguaSeeker backend.

**Architecture:** Trait-based backend abstraction (`FileOps`) with local (`std::fs`) and S3 (`aws-sdk-s3`) implementations. `File` Python class auto-dispatches by path scheme (`/local/path` vs `s3://bucket/key`). Core operations are sync; heavy operations (large copy, compress, extract, parallel batch) provide async versions via `tokio::task::spawn_blocking`. Hash dedup uses SHA-256 content hashing.

**Tech Stack:** Rust, PyO3 0.28, tokio, aws-sdk-s3, zip, tar, sha2, hex

---

## Confirmed Requirements

| Requirement | Decision |
|---|---|
| File "改" | rename / move / copy only |
| File "查" | read content + metadata |
| Compress/Extract | zip + tar + tar.gz |
| Large file | chunk-based, auto chunk size by file size |
| Sync/Async | core sync, heavy ops async via `spawn_blocking` |
| Parallel batch | yes, return success/failure lists |
| Callers | `src/` Python code only |
| Error handling | unified `PyRuntimeError` |
| Interface | class style with context manager (`with`) |
| read() | default bytes, `as_text=True` for str |
| Chunk size | auto based on file size |
| Parallel failure | skip failed, return success/failure lists |
| metadata() | Python dict, consistent keys across backends |
| S3 rename | transparent copy + delete |
| S3 auth | constructor params (access_key, secret_key, endpoint, region) |
| S3 paths | `s3://bucket/key` scheme |
| Local mkdir | auto create parent dirs |
| Hash dedup | SHA-256 content hashing for dedup |

---

## Directory Structure

```
backend/libs/files-io/
├── Cargo.toml
├── pyproject.toml
├── src/
│   ├── lib.rs              # PyO3 module entry, registers all functions/classes
│   ├── error.rs            # FileError enum + Into<PyErr>
│   ├── hash.rs             # SHA-256 hashing utilities
│   ├── archive/
│   │   ├── mod.rs          # Archive trait + dispatch
│   │   ├── zip.rs          # zip compress/extract
│   │   └── tar_gz.rs       # tar + tar.gz compress/extract
│   ├── backends/
│   │   ├── mod.rs          # FileOps trait definition
│   │   ├── local.rs        # std::fs implementation
│   │   └── s3.rs           # aws-sdk-s3 implementation
│   └── py/
│       ├── mod.rs          # py/ module root
│       └── file.rs         # File Python class (PyO3)
└── tests/
    └── test_files_io.py    # Python integration tests
```

---

### Task 1: Project Skeleton — Cargo.toml + Module Stubs

**Files:**
- Modify: `backend/libs/files-io/Cargo.toml`
- Create: `backend/libs/files-io/src/error.rs`
- Create: `backend/libs/files-io/src/hash.rs`
- Create: `backend/libs/files-io/src/backends/mod.rs`
- Create: `backend/libs/files-io/src/archive/mod.rs`
- Create: `backend/libs/files-io/src/py/mod.rs`
- Modify: `backend/libs/files-io/src/lib.rs`

**Step 1: Update Cargo.toml with all dependencies**

```toml
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：[package]
```

**Step 2: Create error.rs**

```rust
[已省略 29 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use thiserror::Error;
```

**Step 3: Create hash.rs stub**

```rust
use sha2::{Digest, Sha256};
use std::io::Read;
use std::path::Path;
use crate::error::FileError;

/// Compute SHA-256 hash of a file, reading in chunks.
pub fn hash_file(path: &Path) -> Result<String, FileError> {
    let mut file = std::fs::File::open(path)?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 1024 * 1024]; // 1MB chunks for hashing
    loop {
        let n = file.read(&mut buf)?;
        if n == 0 { break; }
        hasher.update(&buf[..n]);
    }
    Ok(hex::encode(hasher.finalize()))
}

/// Compute SHA-256 hash of bytes.
pub fn hash_bytes(data: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(data);
    hex::encode(hasher.finalize())
}
```

**Step 4: Create backends/mod.rs stub**

```rust
pub mod local;
pub mod s3;
```

**Step 5: Create archive/mod.rs stub**

```rust
pub mod zip;
pub mod tar_gz;
```

**Step 6: Create py/mod.rs stub**

```rust
pub mod file;
```

**Step 7: Update lib.rs**

```rust
mod error;
mod hash;
mod backends;
mod archive;
mod py;

use pyo3::prelude::*;

#[pymodule]
fn files_io(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<py::file::File>()?;
    Ok(())
}
```

**Step 8: Verify it compiles**

Run: `cd backend/libs/files-io && cargo check`
Expected: compiles (may have warnings about unused imports)

**Step 9: Commit**

```bash
git add backend/libs/files-io/
git commit -m "feat(files-io): project skeleton with module stubs and dependencies"
```

---

### Task 2: FileOps Trait + Local Backend — Core Read/Write/Metadata

**Files:**
- Create: `backend/libs/files-io/src/backends/local.rs`

**Step 1: Define FileOps trait in backends/mod.rs**

```rust
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：pub mod local;
```

**Step 2: Implement local.rs**

```rust
[已省略 137 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use super::{FileMetadata, FileOps};
```

**Step 3: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`
Expected: compiles successfully

**Step 4: Commit**

```bash
git add backend/libs/files-io/src/backends/
git commit -m "feat(files-io): FileOps trait and local backend implementation"
```

---

### Task 3: S3 Backend

**Files:**
- Create: `backend/libs/files-io/src/backends/s3.rs`

**Step 1: Implement s3.rs**

```rust
[已省略 195 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use super::{FileMetadata, FileOps};
```

**Step 2: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`
Expected: compiles (may need to adjust AWS SDK API calls based on exact version)

**Step 3: Commit**

```bash
git add backend/libs/files-io/src/backends/s3.rs
git commit -m "feat(files-io): S3 backend implementation with transparent rename"
```

---

### Task 4: Archive — zip compress/extract

**Files:**
- Create: `backend/libs/files-io/src/archive/zip.rs`

**Step 1: Implement zip.rs**

```rust
[已省略 71 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use crate::error::FileError;
```

**Step 2: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 3: Commit**

```bash
git add backend/libs/files-io/src/archive/zip.rs
git commit -m "feat(files-io): zip compress and extract"
```

---

### Task 5: Archive — tar + tar.gz compress/extract

**Files:**
- Create: `backend/libs/files-io/src/archive/tar_gz.rs`

**Step 1: Implement tar_gz.rs**

```rust
[已省略 72 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use crate::error::FileError;
```

**Step 2: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 3: Commit**

```bash
git add backend/libs/files-io/src/archive/tar_gz.rs
git commit -m "feat(files-io): tar and tar.gz compress and extract"
```

---

### Task 6: File Python Class — Core API

**Files:**
- Create: `backend/libs/files-io/src/py/file.rs`

**Step 1: Implement File class**

```rust
[已省略 165 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use crate::backends::{local::LocalBackend, s3::S3Backend, FileMetadata, FileOps};
```

**Step 2: Update lib.rs to use the correct module path**

```rust
mod error;
mod hash;
mod backends;
mod archive;
mod py;

use pyo3::prelude::*;

#[pymodule]
fn files_io(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<py::file::File>()?;
    Ok(())
}
```

**Step 3: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 4: Commit**

```bash
git add backend/libs/files-io/src/py/
git commit -m "feat(files-io): File Python class with read, write, metadata, hash"
```

---

### Task 7: File Class — Archive Operations

**Files:**
- Modify: `backend/libs/files-io/src/py/file.rs`

**Step 1: Add archive methods to File class**

Add these methods inside the `#[pymethods]` block of `File`:

```rust
[已省略 32 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：/// Compress directory to archive. Format: "zip", "tar", "tar.gz".
```

**Step 2: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 3: Commit**

```bash
git add backend/libs/files-io/src/py/file.rs
git commit -m "feat(files-io): compress and extract methods on File class"
```

---

### Task 8: Parallel Batch Operations

**Files:**
- Modify: `backend/libs/files-io/src/py/file.rs`
- Modify: `backend/libs/files-io/src/py/mod.rs`

**Step 1: Add parallel module to py/mod.rs**

```rust
pub mod file;
pub mod parallel;
```

**Step 2: Create py/parallel.rs**

```rust
[已省略 109 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use crate::backends::{local::LocalBackend, s3::S3Backend, FileOps};
```

**Step 3: Register parallel functions in lib.rs**

```rust
mod error;
mod hash;
mod backends;
mod archive;
mod py;

use pyo3::prelude::*;

#[pymodule]
fn files_io(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<py::file::File>()?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_copy, m)?)?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_compress, m)?)?;
    Ok(())
}
```

**Step 4: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 5: Commit**

```bash
git add backend/libs/files-io/src/py/ backend/libs/files-io/src/lib.rs
git commit -m "feat(files-io): parallel batch copy and compress operations"
```

---

### Task 9: Async Versions of Heavy Operations

**Files:**
- Modify: `backend/libs/files-io/src/py/file.rs`
- Modify: `backend/libs/files-io/src/py/parallel.rs`

**Step 1: Add async methods to File class**

Add inside `#[pymethods]` block:

```rust
[已省略 51 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：/// Async version of copy. Uses spawn_blocking.
```

**Step 2: Add async versions of parallel functions to parallel.rs**

```rust
/// Async parallel copy using spawn_blocking.
#[pyfunction]
#[pyo3(signature = (sources, destinations, access_key=None, secret_key=None, endpoint=None, region=None))]
pub fn parallel_copy_async<'py>(
    py: Python<'py>,
    sources: Vec<String>,
    destinations: Vec<String>,
    access_key: Option<String>,
    secret_key: Option<String>,
    endpoint: Option<String>,
    region: Option<String>,
) -> PyResult<Bound<'py, PyAny>> {
    pyo3_async_runtimes::tokio::future_into_py(py, async move {
        let result = tokio::task::spawn_blocking(move || {
            // Same logic as parallel_copy but returns raw result
            Python::attach(|py| {
                parallel_copy(py, sources, destinations, access_key, secret_key, endpoint, region)
            })
        }).await.map_err(|e| FileError::Other(e.to_string()))??;
        Ok(result)
    })
}
```

**Step 3: Register async functions in lib.rs**

```rust
#[pymodule]
fn files_io(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<py::file::File>()?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_copy, m)?)?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_compress, m)?)?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_copy_async, m)?)?;
    Ok(())
}
```

**Step 4: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 5: Commit**

```bash
git add backend/libs/files-io/src/
git commit -m "feat(files-io): async versions of heavy operations via spawn_blocking"
```

---

### Task 10: Hash Deduplication Utility

**Files:**
- Modify: `backend/libs/files-io/src/py/file.rs`
- Modify: `backend/libs/files-io/src/py/mod.rs`

**Step 1: Create py/dedup.rs**

```rust
[已省略 40 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：use crate::hash;
```

**Step 2: Update py/mod.rs**

```rust
pub mod file;
pub mod parallel;
pub mod dedup;
```

**Step 3: Register in lib.rs**

```rust
#[pymodule]
fn files_io(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<py::file::File>()?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_copy, m)?)?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_compress, m)?)?;
    m.add_function(wrap_pyfunction!(py::parallel::parallel_copy_async, m)?)?;
    m.add_function(wrap_pyfunction!(py::dedup::check_duplicate, m)?)?;
    m.add_function(wrap_pyfunction!(py::dedup::batch_hash, m)?)?;
    Ok(())
}
```

**Step 4: Verify compilation**

Run: `cd backend/libs/files-io && cargo check`

**Step 5: Commit**

```bash
git add backend/libs/files-io/src/
git commit -m "feat(files-io): hash deduplication with check_duplicate and batch_hash"
```

---

### Task 11: Build the Extension + Python Tests

**Files:**
- Create: `backend/libs/files-io/tests/test_files_io.py`

**Step 1: Build the extension**

Run: `cd backend/libs/files-io && maturin develop`
Expected: builds and installs `files_io` into the current Python environment

**Step 2: Write Python tests**

```python
[已省略 151 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Integration tests for files_io module."""
```

**Step 3: Run tests**

Run: `cd backend/libs/files-io && uv run pytest tests/test_files_io.py -v`
Expected: all tests pass

**Step 4: Commit**

```bash
git add backend/libs/files-io/tests/
git commit -m "test(files-io): Python integration tests for all features"
```

---

### Task 12: pyproject.toml + Backend Integration

**Files:**
- Modify: `backend/libs/files-io/pyproject.toml`
- Modify: `backend/pyproject.toml` (if needed)

**Step 1: Update pyproject.toml with optional dev deps**

```toml
[build-system]
requires = ["maturin>=1.13,<2.0"]
build-backend = "maturin"

[project]
name = "files-io"
requires-python = ">=3.10"
classifiers = [
    "Programming Language :: Rust",
    "Programming Language :: Python :: Implementation :: CPython",
]
dynamic = ["version"]

[tool.maturin]
features = ["pyo3/extension-module"]
```

**Step 2: Add files-io to backend dependencies if not already present**

Check `backend/pyproject.toml` and add:
```toml
[project]
dependencies = [
    # ... existing deps ...
    "files-io",  # local path dependency
]

[tool.uv.sources]
files-io = { path = "libs/files-io", editable = true }
```

**Step 3: Install and verify**

Run: `cd backend && uv pip install -e "libs/files-io"`
Run: `python -c "import files_io; print('files_io imported successfully')"`

**Step 4: Commit**

```bash
git add backend/libs/files-io/pyproject.toml backend/pyproject.toml
git commit -m "chore(files-io): configure pyproject.toml and backend integration"
```

---

### Task 13: Final Verification + Lint

**Step 1: Run Rust clippy**

Run: `cd backend/libs/files-io && cargo clippy -- -D warnings`
Expected: no warnings

**Step 2: Run all Python tests**

Run: `cd backend/libs/files-io && uv run pytest tests/ -v`
Expected: all pass

**Step 3: Run ruff on any Python files**

Run: `cd backend && ruff check`

**Step 4: Final commit if needed**

```bash
git add -A
git commit -m "chore(files-io): lint fixes and final verification"
```

---

## Summary of Public API

### `files_io.File(path, access_key=None, secret_key=None, endpoint=None, region=None)`

| Method | Sync | Async | Description |
|---|---|---|---|
| `read(as_text=False)` | yes | — | Read file, bytes or str |
| `read_chunk(offset, size)` | yes | — | Read partial file |
| `write(data)` | yes | — | Write bytes or str |
| `exists()` | yes | — | Check existence |
| `metadata()` | yes | — | Returns dict with size, mtime, etc. |
| `rename(dst)` | yes | — | Rename/move |
| `copy(dst)` | yes | `copy_async(dst)` | Copy file |
| `remove()` | yes | — | Delete file |
| `remove_dir_all()` | yes | — | Delete dir recursively |
| `list_dir()` | yes | — | List directory entries |
| `content_hash()` | yes | — | SHA-256 hash |
| `compress(output, format)` | yes | `compress_async(output, format)` | Dir → archive |
| `extract(output_dir)` | yes | `extract_async(output_dir)` | Archive → dir |

### `files_io.parallel_copy(sources, destinations, ...)`

Returns `{success: [...], failed: [{path, error}]}`

### `files_io.parallel_compress(dir_paths, output_paths, format)`

Returns `{success: [...], failed: [{path, error}]}`

### `files_io.check_duplicate(file_path, known_hashes)`

Returns `{hash: str, is_duplicate: bool}`

### `files_io.batch_hash(file_paths)`

Returns `{hashes: {path: hash}, errors: {path: error}}`
