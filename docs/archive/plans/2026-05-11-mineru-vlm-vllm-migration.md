# MinerU VLM + vllm 全量迁移 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.
**Status:** completed
**Created:** 2026-05-11
**Completed:** 2026-05-11
**PR:** ~


**Goal:** 将 model-server 的所有推理后端（Embedding / Rerank / LLM）统一迁移到 vllm，并新增 MinerU2.5-Pro-2604-1.2B VLM 服务，提供 OpenAI 兼容的多模态 `/v1/chat/completions` 端点。

**Architecture:** 所有模型服务从 sentence-transformers / 占位符迁移到 vllm.LLM 统一引擎。Embedding 使用 `task="embed"` + `model.embed()`，Rerank 使用 `task="score"` + `model.score()`，MinerU VLM 使用 `MinerUClient(backend="vllm-engine")`。每个服务独立持有 vllm.LLM 实例，通过 `VLLM_GPU_MEMORY_UTILIZATION` 控制显存分配。API 层在 `/v1/chat/completions` 上支持多模态消息（text + base64 image），返回结构化 ParseResult JSON。

**Tech Stack:** Python 3.12+, FastAPI, vllm >= 0.10.1, mineru_vl_utils, Pydantic v2, loguru, uv

---

## Task 1: Update Dependencies

**Files:**
- Modify: `backend/pyproject.toml`

**Step 1: Add vllm and mineru_vl_utils to dependencies**

在 `backend/pyproject.toml` 的 `dependencies` 列表中追加：

```toml
"vllm>=0.10.1",
"mineru_vl_utils",
```

**Step 2: Run uv lock to resolve**

```bash
cd backend && uv lock
```

Expected: Lock file updated, no conflicts.

**Step 3: Install new dependencies**

```bash
cd backend && uv pip install -e ".[dev]"
```

Expected: vllm and mineru_vl_utils installed successfully.

**Step 4: Verify imports work**

```bash
cd backend && uv run python -c "import vllm; print(vllm.__version__)"
cd backend && uv run python -c "from mineru_vl_utils import MinerUClient, MinerULogitsProcessor; print('OK')"
```

Expected: Both print without error.

**Step 5: Commit**

```bash
git add backend/pyproject.toml backend/uv.lock
git commit -m "deps: add vllm>=0.10.1 and mineru_vl_utils for unified inference backend"
```

---

## Task 2: Add VLM Config

**Files:**
- Modify: `backend/services/model-server/app/config.py`

**Step 1: Write test for new config fields**

```python
# backend/services/model-server/tests/test_config.py
import os


def test_vlm_config_defaults(monkeypatch):
    monkeypatch.setenv("VLM_MODEL_ID", "opendatalab/MinerU2.5-Pro-2604-1.2B")
    # Clear lru_cache
    from app.config import Settings, get_config
    get_config.cache_clear()

    cfg = Settings()
    assert cfg.vlm_model_id == "opendatalab/MinerU2.5-Pro-2604-1.2B"
    assert cfg.vlm_image_analysis is False
    assert cfg.vllm_gpu_memory_utilization == 0.9


def test_vlm_config_empty_by_default(monkeypatch):
    monkeypatch.delenv("VLM_MODEL_ID", raising=False)
    from app.config import Settings, get_config
    get_config.cache_clear()

    cfg = Settings()
    assert cfg.vlm_model_id == ""
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest services/model-server/tests/test_config.py -v
```

Expected: FAIL — `Settings` has no `vlm_model_id` field.

**Step 3: Add config fields**

在 `backend/services/model-server/app/config.py` 的 `Settings` 类中，`llm_model_id` 字段之后追加：

```python
    # VLM model (MinerU)
    vlm_model_id: str = ""
    vlm_image_analysis: bool = False

    # vllm shared settings
    vllm_gpu_memory_utilization: float = 0.9
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest services/model-server/tests/test_config.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/services/model-server/app/config.py backend/services/model-server/tests/test_config.py
git commit -m "feat(model-server): add VLM and vllm config fields"
```

---

## Task 3: Add VLM API Schemas

**Files:**
- Modify: `backend/services/model-server/app/models/schemas.py`
- Modify: `backend/services/model-server/app/models/__init__.py`

**Step 1: Write test for VLM schemas**

```python
[已省略 53 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/services/model-server/tests/test_vlm_schemas.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest services/model-server/tests/test_vlm_schemas.py -v
```

Expected: FAIL — cannot import VLMExtractRequest.

**Step 3: Add VLM schemas to schemas.py**

在 `backend/services/model-server/app/models/schemas.py` 末尾追加：

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# ── VLM / MinerU Extraction ─────────────────────────────────────────────
```

**Step 4: Update models/__init__.py**

在 `backend/services/model-server/app/models/__init__.py` 中追加 VLM 相关导入和 `__all__` 条目：

```python
from .schemas import (
    # ... existing imports ...
    VLMExtractRequest,
    VLMExtractResponse,
    VLMPageContent,
    VLMDocumentMetadata,
    VLMFigurePosition,
    VLMTableStructure,
    VLMUsage,
)
```

并在 `__all__` 列表中追加对应条目。

**Step 5: Run test to verify it passes**

```bash
cd backend && uv run pytest services/model-server/tests/test_vlm_schemas.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/services/model-server/app/models/ backend/services/model-server/tests/test_vlm_schemas.py
git commit -m "feat(model-server): add VLM extraction request/response schemas"
```

---

## Task 4: Add VLM ModelType Enum

**Files:**
- Modify: `backend/services/model-server/app/enums/model_type.py`

**Step 1: Add VLM enum value**

```python
class ModelType(StrEnum):
    EMBEDDING = "embedding"
    RERANK = "rerank"
    LLM = "llm"
    VLM = "vlm"
```

**Step 2: Verify import**

```bash
cd backend && uv run python -c "from app.enums.model_type import ModelType; print(ModelType.VLM)"
```

Expected: `vlm`

**Step 3: Commit**

```bash
git add backend/services/model-server/app/enums/model_type.py
git commit -m "feat(model-server): add VLM to ModelType enum"
```

---

## Task 5: Refactor EmbeddingService to vllm

**Files:**
- Modify: `backend/services/model-server/app/domain/embedding.py`
- Modify: `backend/services/model-server/app/domain/base.py`

**Step 1: Write test for vllm-based embedding**

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/services/model-server/tests/test_embedding_vllm.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest services/model-server/tests/test_embedding_vllm.py -v
```

Expected: FAIL — EmbeddingService doesn't accept `gpu_memory_utilization` or use vllm.

**Step 3: Remove `_require_cuda` from base.py**

在 `backend/services/model-server/app/domain/base.py` 中：
- 删除 `_require_cuda()` 函数
- 删除 `__init__` 中的 `self._device = _require_cuda()` 行
- 添加 `gpu_memory_utilization` 参数到 `__init__`：

```python
class BaseModelService(ABC):
    def __init__(self, model_id: str, gpu_memory_utilization: float = 0.9) -> None:
        self._model_id = model_id
        self._model = None
        self._ready = False
        self._gpu_memory_utilization = gpu_memory_utilization
```

同时移除 `import torch`（不再需要）。

**Step 4: Rewrite EmbeddingService**

将 `backend/services/model-server/app/domain/embedding.py` 整体重写：

```python
[已省略 41 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Embedding inference service via vllm."""
```

**Step 5: Run test to verify it passes**

```bash
cd backend && uv run pytest services/model-server/tests/test_embedding_vllm.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/services/model-server/app/domain/base.py backend/services/model-server/app/domain/embedding.py backend/services/model-server/tests/test_embedding_vllm.py
git commit -m "refactor(model-server): migrate EmbeddingService from sentence-transformers to vllm"
```

---

## Task 6: Refactor RerankService to vllm

**Files:**
- Modify: `backend/services/model-server/app/domain/rerank.py`

**Step 1: Write test for vllm-based rerank**

```python
# backend/services/model-server/tests/test_rerank_vllm.py
from unittest.mock import MagicMock, patch


def test_rerank_service_infer():
    """Verify infer() calls vllm score and returns scores."""
    mock_output = MagicMock()
    mock_output.outputs.score = 0.85

    with patch("app.domain.rerank._require_cuda", return_value="cuda"):
        with patch("app.domain.rerank.vllm.LLM") as mock_llm_cls:
            mock_llm = MagicMock()
            mock_llm.score.return_value = [mock_output]
            mock_llm_cls.return_value = mock_llm

            from app.domain.rerank import RerankService
            svc = RerankService(model_id="BAAI/bge-reranker-v2-m3")
            scores = svc.infer("query", ["doc1"])

            mock_llm.score.assert_called_once()
            assert len(scores) == 1
            assert scores[0] == 0.85
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest services/model-server/tests/test_rerank_vllm.py -v
```

Expected: FAIL — RerankService doesn't use vllm.

**Step 3: Rewrite RerankService**

将 `backend/services/model-server/app/domain/rerank.py` 整体重写：

```python
[已省略 38 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Rerank inference service via vllm."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest services/model-server/tests/test_rerank_vllm.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/services/model-server/app/domain/rerank.py backend/services/model-server/tests/test_rerank_vllm.py
git commit -m "refactor(model-server): migrate RerankService from sentence-transformers to vllm"
```

---

## Task 7: Implement MinerU VLM Service

**Files:**
- Modify: `backend/services/model-server/app/domain/llm.py`

**Step 1: Write test for VLM service**

```python
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/services/model-server/tests/test_vlm_service.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest services/model-server/tests/test_vlm_service.py -v
```

Expected: FAIL — LLMService doesn't support vllm or MinerUClient.

**Step 3: Rewrite LLMService as VLM-capable service**

将 `backend/services/model-server/app/domain/llm.py` 整体重写：

```python
[已省略 80 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""MinerU VLM inference service via vllm + MinerUClient."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest services/model-server/tests/test_vlm_service.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/services/model-server/app/domain/llm.py backend/services/model-server/tests/test_vlm_service.py
git commit -m "feat(model-server): implement MinerU VLM service with vllm + MinerUClient"
```

---

## Task 8: Add VLM API Route

**Files:**
- Create: `backend/services/model-server/app/api/vlm.py`
- Modify: `backend/services/model-server/app/api/__init__.py` (if exists)

**Step 1: Write test for VLM API endpoint**

```python
[已省略 71 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/services/model-server/tests/test_vlm_api.py
```

**Step 2: Run test to verify it fails**

```bash
cd backend && uv run pytest services/model-server/tests/test_vlm_api.py -v
```

Expected: FAIL — `app.api.vlm` module doesn't exist.

**Step 3: Create VLM API route**

创建 `backend/services/model-server/app/api/vlm.py`：

```python
[已省略 105 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""VLM / MinerU extraction API route — OpenAI-compatible multimodal endpoint."""
```

**Step 4: Run test to verify it passes**

```bash
cd backend && uv run pytest services/model-server/tests/test_vlm_api.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/services/model-server/app/api/vlm.py backend/services/model-server/tests/test_vlm_api.py
git commit -m "feat(model-server): add VLM extraction API route at /v1/chat/completions"
```

---

## Task 9: Wire VLM into main.py

**Files:**
- Modify: `backend/services/model-server/main.py`

**Step 1: Write test for main.py wiring**

```python
# backend/services/model-server/tests/test_main_wiring.py
from unittest.mock import patch, MagicMock


def test_main_imports():
    """Verify main.py can be imported without errors (mocking heavy deps)."""
    with patch("app.domain.embedding.vllm.LLM"):
        with patch("app.domain.rerank.vllm.LLM"):
            with patch("app.domain.llm.vllm.LLM"):
                with patch("app.domain.llm.MinerUClient"):
                    with patch("app.domain.base._require_cuda", return_value="cuda"):
                        # Just verify import doesn't crash
                        import importlib
                        import app.api.vlm as vlm_mod
                        assert hasattr(vlm_mod, "router")
```

**Step 2: Run test to verify it passes (current state)**

```bash
cd backend && uv run pytest services/model-server/tests/test_main_wiring.py -v
```

Expected: PASS (vlm module exists from Task 8).

**Step 3: Update main.py**

在 `backend/services/model-server/main.py` 中：

添加 import：
```python
from app.api import chat, embedding, health, rerank, vlm
```

修改服务构建部分：
```python
cfg = get_config()

_embedding_svc = EmbeddingService(
    model_id=cfg.embedding_model_id,
    gpu_memory_utilization=cfg.vllm_gpu_memory_utilization,
)
_rerank_svc = RerankService(
    model_id=cfg.rerank_model_id,
    gpu_memory_utilization=cfg.vllm_gpu_memory_utilization,
)
_llm_svc = LLMService(
    model_id=cfg.vlm_model_id,
    gpu_memory_utilization=cfg.vllm_gpu_memory_utilization,
    image_analysis=cfg.vlm_image_analysis,
) if cfg.vlm_model_id else None
```

添加 VLM bind 和 router：
```python
embedding.bind(_embedding_svc)
rerank.bind(_rerank_svc)
if _llm_svc:
    chat.bind(_llm_svc)
    vlm.bind(_llm_svc)
```

更新 health 注册：
```python
health.register_services({
    "embedding": _embedding_svc,
    "rerank": _rerank_svc,
    **({"vlm": _llm_svc} if _llm_svc else {}),
})
```

添加 router：
```python
app.include_router(embedding.router)
app.include_router(rerank.router)
app.include_router(chat.router)
app.include_router(vlm.router)
app.include_router(health.router)
```

更新启动日志：
```python
logger.info("  VLM       : {id}", id=cfg.vlm_model_id or "(not configured)")
```

**Step 4: Verify no import errors**

```bash
cd backend && uv run python -c "
import sys
sys.path.insert(0, 'services/model-server')
# Quick import check
from app.api import vlm
print('VLM router imported OK')
"
```

Expected: `VLM router imported OK`

**Step 5: Commit**

```bash
git add backend/services/model-server/main.py
git commit -m "feat(model-server): wire VLM service into main.py with vllm config"
```

---

## Task 10: Update README

**Files:**
- Modify: `backend/services/model-server/README.md`

**Step 1: Update README**

更新 `backend/services/model-server/README.md`：

1. 更新依赖安装命令（移除 sentence-transformers，添加 vllm + mineru_vl_utils）
2. 添加 VLM API 端点文档
3. 添加 VLM 配置变量文档
4. 更新项目结构（vlm.py 在 api/ 和 domain/ 中）
5. 更新示例 curl 命令

关键变更：

```markdown
## 快速启动

```bash
cd services/model-server

# 安装依赖（复用 backend venv，vllm 由 pyproject.toml 管理）
uv pip install -e "../../.[dev]"

# 启动（默认 8001）
uv run python main.py
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查，返回各模型就绪状态 |
| `POST` | `/v1/embeddings` | 向量嵌入（vllm） |
| `POST` | `/v1/rerank` | 重排序（vllm） |
| `POST` | `/v1/chat/completions` | VLM 文档提取（MinerU + vllm，多模态） |

### VLM 文档提取

```bash
curl http://localhost:8001/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "opendatalab/MinerU2.5-Pro-2604-1.2B",
    "messages": [
      {"role": "user", "content": [
        {"type": "text", "text": "Extract this document."},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,<BASE64_IMAGE>"}}
      ]}
    ]
  }'
```

响应格式：
```json
{
  "id": "vlm-abc123",
  "object": "vlm.extraction",
  "model": "opendatalab/MinerU2.5-Pro-2604-1.2B",
  "metadata": {"total_pages": 1, "title": null},
  "pages": [{"page_number": 1, "markdown": "...", "figures": [], "tables": []}],
  "full_markdown": "...",
  "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
}
```

## 配置

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `VLM_MODEL_ID` | _(空)_ | MinerU VLM 模型，配置后启用 VLM 端点 |
| `VLM_IMAGE_ANALYSIS` | `false` | 是否启用图像/图表分析 |
| `VLLM_GPU_MEMORY_UTILIZATION` | `0.9` | vllm GPU 显存分配比例 |
```

**Step 2: Commit**

```bash
git add backend/services/model-server/README.md
git commit -m "docs(model-server): update README for vllm migration and VLM endpoint"
```

---

## Task 11: Verify Full Integration

**Step 1: Run all model-server tests**

```bash
cd backend && uv run pytest services/model-server/tests/ -v
```

Expected: All tests PASS.

**Step 2: Run ruff lint**

```bash
cd backend && uv run ruff check services/model-server/
```

Expected: No errors.

**Step 3: Verify imports**

```bash
cd backend && uv run python -c "
import sys
sys.path.insert(0, 'services/model-server')
from app.models import VLMExtractRequest, VLMExtractResponse
from app.api.vlm import router
from app.enums.model_type import ModelType
print('All imports OK')
print(f'ModelType.VLM = {ModelType.VLM}')
"
```

Expected: `All imports OK` and `ModelType.VLM = vlm`

**Step 4: Commit any fixes**

If lint or tests found issues, fix and commit.

---

## Task 12: Archive Plan Document

**Step 1: Move plan to archive**

```bash
mv docs/planned/2026-05-11-mineru-vlm-vllm-migration.md docs/archive/
```

**Step 2: Update progress.txt**

```bash
echo "[2026-05-11] MinerU VLM + vllm migration [DONE]" >> progress.txt
```

---

## Summary of Changes

| File | Action | Description |
|------|--------|-------------|
| `backend/pyproject.toml` | Modify | Add vllm, mineru_vl_utils deps |
| `app/config.py` | Modify | Add vlm_model_id, vlm_image_analysis, vllm_gpu_memory_utilization |
| `app/models/schemas.py` | Modify | Add VLM request/response schemas |
| `app/models/__init__.py` | Modify | Export VLM schemas |
| `app/enums/model_type.py` | Modify | Add VLM enum |
| `app/domain/base.py` | Modify | Remove torch CUDA check, add gpu_memory_utilization |
| `app/domain/embedding.py` | Rewrite | vllm.LLM with task="embed" |
| `app/domain/rerank.py` | Rewrite | vllm.LLM with task="score" |
| `app/domain/llm.py` | Rewrite | vllm.LLM + MinerUClient |
| `app/api/vlm.py` | Create | /v1/chat/completions multimodal endpoint |
| `main.py` | Modify | Wire VLM, update config params |
| `README.md` | Modify | Update docs for vllm + VLM |
| `tests/` | Create | 6 new test files |

## Key Design Decisions

1. **vllm as unified backend** — All three model types (embedding, rerank, VLM) use vllm.LLM with different `task` parameters
2. **MinerUClient wraps vllm** — VLM uses MinerUClient(backend="vllm-engine") for two-step extraction
3. **OpenAI-compatible API** — `/v1/chat/completions` accepts multimodal messages, returns structured ParseResult JSON
4. **GPU memory control** — Single `VLLM_GPU_MEMORY_UTILIZATION` config applied to all services
5. **Shared LLM instance** — chat.py and vlm.py share the same LLMService (MinerU VLM is the LLM)
