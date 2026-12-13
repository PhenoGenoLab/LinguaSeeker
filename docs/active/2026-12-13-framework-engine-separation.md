# Benchmark / 评估框架 / 评估引擎 三层分离（2026-12-13）

**状态：已完成，framework 纯度 0 反向依赖，全部导入验证通过。**

## 三层职责

| 层 | 位置 | 职责 | 导入约束 |
|---|---|---|---|
| **数据** | `benchmark/` | PDF、标注、金标清单、暂存帧、历史下载产物 | 不含引擎代码 |
| **评估框架** | `evaluation/framework/` | 语义定义：契约、匹配算法、聚合、字段/HGVS 归一化、MONDO 本体、layer3 规则、分析方法论 | **禁止 import engine** |
| **评估引擎** | `evaluation/engine/` | 执行：管线驱动、数据集构建、文献获取、脚本、基础设施（paths/pdf/pipeline_client） | 可 import framework |

## 关键修复

- `field_normalize` 原反向依赖 `datasets.clinvar_fused.hgvs_normalize` → 实现移入 `framework/hgvs_normalize.py`
- `analysis` 中 7 个执行型模块（arbitrator/baselines/phase2/n50 的数据加载器）从 framework 移到 `engine/analysis`
- `evidence_metrics`（engine 委托）与 `defaults`（依赖 engine paths）从 framework 移到 engine
- `mondo_hierarchy` 循环自引用 shim 修复，真实实现恢复到 `framework/mondo_hierarchy.py`（273 行）

## 验证

- `compileall` 全树通过
- framework：contracts/aggregate/matching/field_normalize/hgvs_normalize/mondo_hierarchy **全部导入成功，0 处引用 engine**
- engine：core.paths/core.pdf/core.pipeline_client/pipeline.benchmark/runners.pipeline_e2e/defaults **6/6 导入成功**
- 146 个 Python 文件全部分层（framework 52 + engine 95 含 shim）

## 迁移规模

`evaluation/` 4.8M；`benchmark/` 保持 17G 纯数据不变。git rename 可追溯。
