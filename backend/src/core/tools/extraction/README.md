# Extract Evidence 证据提取核心

> 178 字段 A–K ACMG/GDV 证据目录及其确定性工具；抽取由 Phase 3 原文事实链驱动

## 概述

本目录只放**确定性的领域工具与契约**：字段目录、通道与字段资格、分组、值规范化、源文本定位、质量规则、双轨投影、跨轨 reconcile。

**这里没有抽取流水线。** 证据抽取的生产路径是 Phase 3 的原文事实链（`src/pipeline/skills/extraction/service.py` + `runner.py`），由 AgentScope SOP 驱动 extract / verify / translate 三个技能；产出的 `SourceFact` 再经 `projection.py` 投影成这里的 `DualEvidenceExtractionResult`。

历史上本目录曾配套一套多阶段抽取图（relevance → catalog/broad → review → quality），已于 2026-12-08 删除：它没有生产调用方，字段抽取规则与事实链重复。

## 结构

```
extraction/
├── contracts.py              # 数据契约（EvidenceItem、TrackDocument、DualEvidenceExtractionResult 等）
├── projection.py             # 事实链 → 双轨证据投影
├── domain/                   # 178 字段目录、通道与字段资格、字段 profile、值规范化
├── core/                     # 分组、证据链、质量规则、源文本定位、特殊证据校验
├── postprocess/              # 目标字段恢复、英文→原文溯源
├── reconcile/                # 双轨交叉校验
├── verify/                   # 证据验证
└── infrastructure/           # 文档解析与内容块过滤
```

## 核心组件

### 数据契约 (`contracts.py`)

| 类型 | 说明 |
|------|------|
| `TrackDocument` | 单轨文档：文档 ID、格式化文本、内容块、提取目标 |
| `ExtractionTarget` | 基因-疾病假设目标（gene_symbol、disease_name、primary_variant） |
| `EvidenceItem` | 单字段证据项，含 field_id、value、status、source、confidence |
| `EvidenceStatus` | FOUND / NOT_FOUND / NOT_APPLICABLE / NOT_ATTEMPTED / SOURCE_INVALID / OCR_GAP / TABLE_UNGROUNDED / CONTEXT_CONTAMINATION / UNRESOLVED |
| `EvidenceRole` | PRIMARY / PHENOTYPE / CONTEXT |
| `SourceLocation` | 源文本定位：span_id、text_snippet、offsets、page、source_precision |
| `EvidenceChain` | 变异中心证据链 |
| `SpecialEvidenceRecord` | 功能 / 病例对照 / 权威 / 矛盾证据 |
| `QualityReport` | 质量门报告 |
| `DualEvidenceExtractionResult` | 双轨最终结果（原文轨 + 译文轨） |

### 证据目录 (`domain/catalog.py`)

178 字段 A–K 类目，分 3 组：

- **high_signal (74)**：A/B/D/E/J — 变异、病例、人群、预测、权威
- **supporting (81)**：C/F/G/H/I — 分离、功能、病例对照、矛盾、基因
- **curation (23)**：K — 跨论文 GDV 元数据（下游 GDV 管线填充，不参与单篇抽取）

### 投影 (`projection.py`)

`project_dual_result()` 把事实链的 `ChainRun` 转成 `DualEvidenceExtractionResult`：

- 只投影 `supported` 事实进 Phase 4，其余标签保留审计
- 通过 `FACT_CHAIN_V2_TO_CATALOG_FIELD_ID` 将抽取 facet 映射到规范目录 id；未知字段标为 `unresolved`，不伪造 category
- 按 `gene=X|variant=Y` 组装分组 ID
- 原文值保留原语言，英文呈现来自事实链的 presentation 字段

### 确定性工具

| 模块 | 说明 |
|------|------|
| `domain/normalization.py` | `AcmgEvidenceValueNormalizer` — HGVS 校验、基因符号规范化、等位基因频率约束 |
| `domain/field_eligibility.py` | `FieldEligibilityPolicy` — 按提取目标与文档内容决定可提取字段集 |
| `domain/field_profile.py` | 评估 profile 与通道字段资格的交叉 |
| `core/grouping.py` | `GroupAssigner` — 基因/变异中心的分组 ID 分配 |
| `core/evidence_chain.py` | `EvidenceChainBuilder` — 由已定位的分组证据构建身份链 |
| `core/quality.py` | `QualityValidator`、`TargetEntityGuard`、`IntraTrackConflictChecker` |
| `core/source_grounding.py` | `SourceGrounder` — 跨度验证与修复（全角→半角、模糊省略号） |
| `postprocess/target_span_recovery.py` | `TargetSpanFieldRecovery` — 高信号字段恢复（联合父母阴性拆分、编码区 indel 纠正） |
| `postprocess/translation_traceback.py` | `apply_translation_traceback` — 英文轨证据溯源回原文位置 |
| `reconcile/` | 双轨交叉校验：对齐、上下文加权、特征、裁决 |

## 数据流

```
Phase 2 解析结果
    │
    ▼
Phase 3 原文事实链（skills/extraction）
    ├── 分窗 → extract agent → verify agent → translate agent
    ▼
ChainRun（原子事实 + 核验标签 + 英文呈现）
    │
    ▼
projection.project_dual_result()
    │
    ├── 字段资格（domain/field_eligibility）
    ├── 分组（core/grouping）
    └── 质量规则（core/quality）
    ▼
DualEvidenceExtractionResult → Phase 4 标准化
```

## 使用

```python
from src.core.tools.extraction.projection import project_dual_result

dual = project_dual_result(
    run,                      # fact_chain.ChainRun
    extraction_target=target,
    page_ranges=page_ranges,
    target_gene=target.gene_symbol if target else "",
    target_disease=target.disease_name if target else "",
    target_variant=target.primary_variant if target else "",
)
```

## 测试

```bash
cd backend
uv run pytest tests/core/tools/extraction tests/core/shared/tools/fact_chain
```
