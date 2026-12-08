# Parse Document Module Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 实现 PDF 文档解析模块，将 PDF 转换为结构化数据 + Markdown 格式，支持 MinerU (主) 和 PaddleOCR (备) 双引擎自动降级。

**Architecture:** 采用策略模式实现双引擎解析器，分层架构分离 I/O 操作和业务逻辑。`files-io` 负责所有文件 I/O（读取 PDF、写入 MD、去重、临时文件管理），`net-io` (via `rust_io.net`) 负责所有 HTTP 请求（MinerU API 调用），Python 层负责解析逻辑和结果标准化。

**Tech Stack:** Python 3.12, Pydantic (数据契约), rust_io.net (MinerU API via Rust net-io), PaddleOCR-VL-1.5 (本地部署), files-io (Rust PyO3 扩展)

---

## 架构设计

```
parse_document/
├── __init__.py
├── contracts.py          # 数据契约 (Pydantic models)
├── exceptions.py         # 自定义异常
├── base.py              # 抽象基类 ParserStrategy
├── mineru_parser.py     # MinerU HTTP API 实现
├── paddle_parser.py     # PaddleOCR 本地调用实现
├── parser_factory.py    # 策略工厂 + 自动降级逻辑
└── service.py           # 对外服务入口
```

**数据流:**
```
调用方 -> service.py -> parser_factory.py -> [mineru_parser | paddle_parser]
                ↓                           ↓
            contracts.py (ParseResult)   rust_io.net (MinerU API via net-io)
                ↓
            files-io (写 MD / 去重)
```

**MinerU 调用链:**
```
mineru_parser.py
  → rust_io.net.mineru_create_task(url, token, ...)   # Rust HTTP POST
  → rust_io.http.mineru_get_result(task_id, token, ...)  # Rust HTTP GET (轮询)
  → 解析 JSON → ParseResult
```

**PaddleOCR 调用链:**
```
paddle_parser.py
  → asyncio.to_thread(本地模型调用)  # CPU-bound, 在线程池执行
  → 解析结果 → ParseResult
```

---

## Task 1: 定义数据契约 (contracts.py)

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/contracts.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_contracts.py`

**Step 1: Write the failing test**

```python
[已省略 96 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for parse_document contracts."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_contracts.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 49 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Data contracts for document parsing results."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_contracts.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/contracts.py backend/tests/core/ingest_and_digitize_data/parse_document/test_contracts.py
git commit -m "feat(parse-document): add data contracts for PDF parsing results"
```

---

## Task 2: 定义自定义异常 (exceptions.py)

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/exceptions.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_exceptions.py`

**Step 1: Write the failing test**

```python
[已省略 54 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for parse_document exceptions."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_exceptions.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 41 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Custom exceptions for document parsing."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_exceptions.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/exceptions.py backend/tests/core/ingest_and_digitize_data/parse_document/test_exceptions.py
git commit -m "feat(parse-document): add custom exceptions for parser errors"
```

---

## Task 3: 定义抽象基类 (base.py)

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/base.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_base.py`

**Step 1: Write the failing test**

```python
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for parse_document base class."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_base.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Abstract base class for document parsers."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_base.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/base.py backend/tests/core/ingest_and_digitize_data/parse_document/test_base.py
git commit -m "feat(parse-document): add abstract base class for parser strategy"
```

---

## Task 4: 实现 MinerU Parser (mineru_parser.py)

**前置依赖:** `net-io` feat 分支已实现 `rust_io.net.mineru_create_task` 和 `rust_io.net.mineru_get_result`。

**MinerU API 调用链:**
```
Python (mineru_parser.py)
  → rust_io.net.mineru_create_task(url, token, ...)   # 创建解析任务
  → rust_io.net.mineru_get_result(task_id, token, ...)  # 轮询结果
  → 解析返回的 JSON → ParseResult
```

**注意:** MinerU API 是 URL-based，需要先将 PDF 上传到 S3/MinIO 获取 URL，或使用已有的在线 URL。

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/mineru_parser.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_mineru_parser.py`

**Step 1: Write the failing test**

```python
[已省略 83 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for MinerU parser."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_mineru_parser.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 155 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""MinerU API parser implementation via rust_io.net."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_mineru_parser.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/mineru_parser.py backend/tests/core/ingest_and_digitize_data/parse_document/test_mineru_parser.py
git commit -m "feat(parse-document): implement MinerU parser via rust_io.http"
```

---

## Task 5: 实现 PaddleOCR Parser (paddle_parser.py)

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/paddle_parser.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_paddle_parser.py`

**Step 1: Write the failing test**

```python
[已省略 47 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for PaddleOCR parser."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_paddle_parser.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 120 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""PaddleOCR local parser implementation."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_paddle_parser.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/paddle_parser.py backend/tests/core/ingest_and_digitize_data/parse_document/test_paddle_parser.py
git commit -m "feat(parse-document): implement PaddleOCR local parser"
```

---

## Task 6: 实现策略工厂 (parser_factory.py)

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/parser_factory.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_parser_factory.py`

**Step 1: Write the failing test**

```python
[已省略 64 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for parser factory."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_parser_factory.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 52 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Parser factory with automatic fallback strategy."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_parser_factory.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/parser_factory.py backend/tests/core/ingest_and_digitize_data/parse_document/test_parser_factory.py
git commit -m "feat(parse-document): implement parser factory with auto-fallback"
```

---

## Task 7: 实现对外服务入口 (service.py)

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/service.py`
- Test: `backend/tests/core/ingest_and_digitize_data/parse_document/test_service.py`

**Step 1: Write the failing test**

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for parse_document service."""
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_service.py -v`
Expected: FAIL with "ModuleNotFoundError"

**Step 3: Write minimal implementation**

```python
[已省略 81 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Public service interface for document parsing."""
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_service.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/service.py backend/tests/core/ingest_and_digitize_data/parse_document/test_service.py
git commit -m "feat(parse-document): implement public service with file I/O delegation"
```

---

## Task 8: 添加配置到 Settings (config.py)

**Files:**
- Modify: `backend/src/core/config.py`
- Test: `backend/tests/core/test_config.py`

**Step 1: Write the failing test**

```python
"""Tests for PaddleOCR config."""
from src.core.config import Settings


def test_paddle_config_defaults():
    settings = Settings()
    assert hasattr(settings, 'paddle')
    assert settings.paddle.model_path == ""
    assert settings.paddle.use_gpu is False
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/test_config.py::test_paddle_config_defaults -v`
Expected: FAIL

**Step 3: Write minimal implementation**

Add to `backend/src/core/config.py` after `MinerUConfig`:

```python
class PaddleOCRConfig(BaseModel):
    """PaddleOCR local model configuration."""

    model_path: str = ""
    use_gpu: bool = False
    lang: str = "en"
```

Add to `Settings` class:

```python
paddle: PaddleOCRConfig = Field(default_factory=PaddleOCRConfig)
```

**Step 4: Run test to verify it passes**

Run: `cd backend && uv run pytest tests/core/test_config.py::test_paddle_config_defaults -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/core/config.py backend/tests/core/test_config.py
git commit -m "feat(parse-document): add PaddleOCR config to Settings"
```

---

## Task 9: 添加 __init__.py 导出

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/__init__.py`

**Step 1: Write implementation**

```python
[已省略 37 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Document parsing module for PDF to Markdown conversion.
```

**Step 2: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/__init__.py
git commit -m "feat(parse-document): add module exports"
```

---

## Task 10: 集成测试

**Files:**
- Create: `backend/tests/core/ingest_and_digitize_data/parse_document/test_integration.py`

**Step 1: Write integration test**

```python
[已省略 46 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Integration tests for parse_document module."""
```

**Step 2: Commit**

```bash
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_integration.py
git commit -m "test(parse-document): add integration test scaffolding"
```

---

## Task 11: 生成模块文档

**Files:**
- Create: `backend/src/core/ingest_and_digitize_data/parse_document/README.md`

**Step 1: Run module-guide skill**

使用 `skill:module-guide` 生成开发者指南文档。

**Step 2: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/README.md
git commit -m "docs(parse-document): add module developer guide"
```

---

## 任务依赖图

```
Task 1 (contracts.py)
    ↓
Task 2 (exceptions.py)
    ↓
Task 3 (base.py) ← 依赖 Task 1
    ↓
Task 4 (mineru_parser.py) ← 依赖 Task 1, 2, 3
Task 5 (paddle_parser.py) ← 依赖 Task 1, 2, 3
    ↓
Task 6 (parser_factory.py) ← 依赖 Task 4, 5
    ↓
Task 7 (service.py) ← 依赖 Task 6
    ↓
Task 8 (config.py) ← 可与 Task 4-7 并行
Task 9 (__init__.py) ← 依赖 Task 1-7
    ↓
Task 10 (integration test) ← 依赖 Task 7, 8
Task 11 (documentation) ← 依赖 Task 9
```

---

## 验证清单

- [ ] 所有单元测试通过 (`uv run pytest backend/tests/core/ingest_and_digitize_data/parse_document/`)
- [ ] 代码符合 Google Python Style Guide (`uv run ruff check`)
- [ ] 类型检查通过 (无裸 dict 返回值)
- [ ] files-io 用于所有 I/O 操作
- [ ] MinerU API 调用正常
- [ ] PaddleOCR 本地调用正常
- [ ] 自动降级逻辑工作正常
- [ ] 异常处理符合规范
- [ ] 文档完整
