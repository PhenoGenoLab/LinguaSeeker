# benchmark/config — 基准测试集中配置

> 两件事：`defaults.py` 是运行时代码常量的单一来源；`files/` 存放需要复制到消费者位置的静态配置。

## 概述

- **静态文件配置**（`files/`）：直接复制到运行位置，无模板渲染。
- **运行时常量**（`defaults.py`）：供 runner/analysis 代码直接 import，所有路径从 `BENCHMARK_ROOT` 解析，与 CWD 无关。

## 目录结构

```
benchmark/config/
├── __init__.py
├── defaults.py                         # 运行时代码常量（单一来源）
├── files/
│   ├── literature_acquisition/
│   │   ├── rett_config.json            # 复制到 data/inputs/literature_acquisition/
│   │   └── rett_config_02.json
│   └── rett_annotation/
│       ├── config.yaml                 # 复制到 datasets/rett_annotation/
│       └── .env.example                # 密钥模板，复制为 .env（0600）
└── README.md
```

## 部署文件配置

```bash
cp benchmark/config/files/literature_acquisition/rett_config.json \
   benchmark/data/inputs/literature_acquisition/rett_config.json
cp benchmark/config/files/literature_acquisition/rett_config_02.json \
   benchmark/data/inputs/literature_acquisition/rett_config_02.json

cp benchmark/config/files/rett_annotation/config.yaml \
   benchmark/datasets/rett_annotation/config.yaml
cp benchmark/config/files/rett_annotation/.env.example \
   benchmark/datasets/rett_annotation/.env
chmod 600 benchmark/datasets/rett_annotation/.env   # 填入真实密钥
```

目标路径均在 `.gitignore` 中：`benchmark/data/inputs/literature_acquisition/rett_config*.json`、
`benchmark/datasets/rett_annotation/{config.yaml,.env}`。

| 源文件 | 目标位置 | 消费者 |
|---|---|---|
| `files/literature_acquisition/rett_config.json` | `data/inputs/literature_acquisition/rett_config.json` | `runners/literature_rett.py` |
| `files/literature_acquisition/rett_config_02.json` | `data/inputs/literature_acquisition/rett_config_02.json` | `runners/literature_rett.py` |
| `files/rett_annotation/config.yaml` | `datasets/rett_annotation/config.yaml` | `datasets/rett_annotation/src/config.py` |
| `files/rett_annotation/.env.example` | `datasets/rett_annotation/.env` | `datasets/rett_annotation/src/config.py` |

## 运行时常量（`defaults.py`）

```python
from benchmark.config.defaults import (
    DEFAULT_PIPELINE_BASE_URL,   # "http://localhost:8000"
    PHASE2_TERMINAL_STATUSES,    # {"completed", "failed", "skipped"}
    FILTER_TIER1_KEEP_THRESHOLD, # 3
    DEFAULT_SEED_QUERIES,        # 25 个 Rett/MECP2 查询
    RETT_CONFIG_PATH,            # data/inputs/literature_acquisition/rett_config.json
)
```

| 常量 | 值 | 描述 |
|------|-----|------|
| `DEFAULT_PIPELINE_BASE_URL` | `http://localhost:8000` | 后端 API 端点 |
| `PHASE2_TERMINAL_STATUSES` | `{completed, failed, skipped}` | 终态集合 |
| `FILTER_TIER1_KEEP_THRESHOLD` | `3` | 变异过滤保留阈值 |
| `DEFAULT_SEED_QUERIES` | 25 个 Rett/MECP2 查询 | 文献获取种子查询 |
| `RETT_CONFIG_PATH` | `data/inputs/literature_acquisition/rett_config.json` | 规范配置路径 |

## 修改配置

- LLM 端点/模型、MinerU、路径：编辑 `files/rett_annotation/config.yaml`，再复制到目标位置。
- 文献检索配置：编辑 `files/literature_acquisition/rett_config*.json`，再复制。
- 过滤阈值、管线 URL：直接编辑 `defaults.py`，无需复制。
- 密钥：编辑目标位置的 `.env`（从 `.env.example` 复制），不要提交真实值。

## 测试

```bash
cd backend && uv run pytest tests/benchmark/ -q
```
