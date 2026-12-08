# Scripts

> 后端独立脚本——端到端管线测试、配置渲染、元数据回填和术语嵌入构建。

## Overview

`scripts/` 包含独立运行的 Python 脚本，不属于 FastAPI 应用的一部分。主要用于端到端集成测试、配置管理和数据维护。

## Structure

```
scripts/
├── e2e_translate.py               # Phase 2 翻译端到端测试
├── e2e_visualize_feedback.py      # Phase 4 专家审核端到端测试
├── pipeline_shadow_compare.py     # 事实链灰度验收：两版 chain_run 逐项比对
├── backfill_metadata.py           # 源文献元数据回填
└── build_terminology_embeddings.py # pgvector 术语嵌入构建
```

## Key Components

### `pipeline_shadow_compare.py`

比较两次事实链运行（legacy 与 AgentScope），事实、核验标签与英文呈现必须逐项一致；调用次数只报告、不参与判定。

```bash
cd backend
uv run python scripts/pipeline_shadow_compare.py legacy/chain_run.json agent/chain_run.json
```

### `e2e_*.py` 单阶段脚本

```bash
uv run python scripts/e2e_translate.py downloads/paper.pdf
uv run python scripts/e2e_visualize_feedback.py --document-id <id>
```

### `backfill_metadata.py`

从 ground truth 源文件回填 `source_documents.raw_metadata` 和 `literature_profiles.title`：

```bash
uv run python scripts/backfill_metadata.py
```

### `build_terminology_embeddings.py`

为术语子集构建 pgvector 嵌入向量：

```bash
uv run python scripts/build_terminology_embeddings.py
uv run python scripts/build_terminology_embeddings.py --entity-types disease phenotype
uv run python scripts/build_terminology_embeddings.py --source-dbs OMIM HPO MONDO
```

## Dependencies

| 依赖 | 用途 |
|------|------|
| `src.core.config` | 配置加载 |
| `src.core.*` | 核心业务逻辑（各阶段服务） |
| `src.dao.postgresql.*` | 数据库操作（回填脚本） |
| PyYAML / Jinja2 | 配置渲染 |
