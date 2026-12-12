# Benchmark/Evaluation 解耦（2026-12-12）

**状态：已完成迁移，引擎导入全部验证通过。**

## 目标

`benchmark/` 只存数据；评估框架、评估引擎、分析脚本全部解耦到顶层独立包 `evaluation/`。

## 最终布局

### `benchmark/`（纯数据，17G）

| 路径 | 内容 |
|---|---|
| `data/` | 帧、金标、预处理、暂存（含 5.8G `staging/confirmatory-frame-414-r1`） |
| `annotation/` | approved / draft / rejected / ground_truth / archive / logs |
| `pipeline/input` + `pipeline/reports` | 多语种语料与报告 |
| `runners/downloads` | 7.4G 历史下载产物 |
| `layer3/ground_truth` | clingen/rett 金标 PDF |
| `literature_acquisition/downloads` | 获取产物 |

### `evaluation/`（引擎，4.7M）

`core`（contracts/matching/aggregate/paths/pdf/pipeline_client）、`layer3`、`pipeline`、`analysis`、`config`、`optimization`、`runners`、`scripts`、`literature_acquisition`、`datasets`。

导入路径由 `benchmark.<x>` 全部改写为 `evaluation.<x>`（85 个文件）。

## 验证

- `compileall` 全树通过
- `evaluation.core`、`core.contracts`、`core.aggregate`、`core.matching`、`core.paths`、`layer3.evaluate`、`pipeline.benchmark`、`config.defaults` — **8/8 导入成功**
- backend 内无 `benchmark.*` 残留引用

## 清理

- 删除 `annotation/.venv`、`annotation/.env`、`datasets/rett_annotation/.venv`+`.env`（敏感密钥未入库）
- `runners/downloads`、`literature_acquisition/downloads`、`layer3/ground_truth` 保留在 benchmark 作为数据，未复制进 evaluation
- 全部 `__pycache__` 清除
