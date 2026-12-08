# Documentation Index

> 项目文档，按生命周期状态组织。

## 概述

本目录是 Lingua Seeker 所有项目文档的索引和组织中心。文档按生命周期分类：活跃（active/）、计划中（planned/）、归档（archive/），以及模板和图表。

## 目录结构

```text
docs/
├── active/           # 进行中的计划和活跃参考文档
├── planned/          # 尚未开始的计划工作
├── codereview/       # 活跃代码审查（.gitkeep）
├── diagrams/         # Mermaid 流程图（phase1-phase4）
├── archive/
│   ├── plans/        # 已完成或被取代的计划
│   ├── codereview/   # 已完成的代码审查
│   ├── status/       # 历史就绪状态快照
│   ├── papers/       # 论文级证据留痕
│   ├── native-v3/    # native-v3 阶段记录
│   ├── exploratory-2026-11/  # 2026-11 探索性审计（含结论索引）
│   └── deprecated-modules/  # 已移除模块的 README
└── templates/        # plan.md、codereview.md 模板
```

## 分类规则

- `active/` — 进行中的实施计划和活跃参考文档
- `planned/` — 尚未开始的计划工作（`YYYY-MM-DD-<topic>.md`）
- `codereview/` — 活跃代码审查报告
- `diagrams/` — 四个管线阶段的 Mermaid 流程图（`.mmd`）
- `archive/plans/` — 已完成或被取代的计划
- `archive/codereview/` — 已完成的代码审查
- `archive/status/` — 就绪状态的历史快照
- `archive/papers/` — 论文级证据留痕（含本地未入库的大体积数据）
- `archive/native-v3/` — native-v3 阶段记录
- `archive/exploratory-2026-11/` — 2026-11 探索性审计，README 为结论索引
- `archive/deprecated-modules/` — 已移除模块保留的 README
- `templates/` — 可复用文档模板

### 文档迁移时机

| 触发条件 | 从 | 到 |
|---------|-----|-----|
| 开始实施计划 | `planned/` | `active/` |
| 计划完成/合并/被取代 | `active/`（或 `planned/`） | `archive/plans/` |
| 代码审查解决 | `codereview/` | `archive/codereview/` |
| 结论被新协议取代，或只是一轮迭代产物 | `active/` | `archive/<theme>/`（每主题一个 README 索引） |

### 精简规则

`active/` 不是历史仓库。写入前先问一句：**它今天还会改变某个决定吗？**

| 情况 | 处理 |
|---|---|
| 只是某一轮的审计/合成/矩阵产物 | 不新建；把结论并入主题文档或决策契约 |
| 结论已被后续协议取代 | 移到 `archive/<theme>/`，在该主题 README 记一行结论与替代文档 |
| 阶段实施记录的收尾 | 完成即移入 `archive/`，`active/` 只留最终评审 |
| 一次性数值快照 | 入库注明「当时快照，不作为当前评测结果」 |
| 结论仍需被引用 | 保留在 `active/`，状态标 `reference` 而非 `in-progress` |

同一主题超过 3 个版本时，只保留最新一版，旧版归档。

## 命名规范

新文档使用 `YYYY-MM-DD-<kebab-case-description>.md` 格式。

## 活跃计划和参考

`active/` 只保留仍在推进或作为当前依据的文档。2026-11 期间的探索性审计已归入
`archive/exploratory-2026-11/`（含结论索引），native-v3 阶段记录归入 `archive/native-v3/`。

### 当前方向与金标

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-12-06 | [414 独立确认簇抽样框协议 R1](active/2026-12-06-confirmatory-frame-414-r1.md) | in-progress |
| 2026-12-06 | [Variant-case DORA 文献筛选](active/2026-12-06-variant-case-dora-screening.md) | in-progress |
| 2026-12-03 | [统一专家金标准与多语种证据验证 R1](active/2026-12-03-unified-expert-gold-standard-r1.md) | in-progress |
| 2026-12-03 | [多语种双语可见性统计报告 R2](active/2026-12-03-paired-visibility-100-article-statistical-report-r2.md) | in-progress |
| 2026-12-03 | [Paired-visibility local source ledger](active/2026-12-03-paired-visibility-local-source-ledger-module-guide-r1.md) | in-progress |
| 2026-12-03 | [Paired-visibility source integrity and replacement queues](active/2026-12-03-paired-visibility-source-integrity-module-guide-r1.md) | in-progress |
| 2026-12-02 | [ACMG 多语种研究方向调整 R2](active/2026-12-02-acmg-multilingual-research-direction-r2.md) | in-progress |
| 2026-12-02 | [多语种双语证据可见性 100 篇审计 R1](active/2026-12-02-paired-visibility-100-article-audit-r1.md) | in-progress |
| 2026-12-02 | [Paired Visibility Pre-screen Scripts](active/2026-12-02-paired-visibility-pre-screen-module-guide-r1.md) | in-progress |

### 架构与管线决策

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-11-17 | [Pipeline 阶段 0–1 迁移实施记录](active/2026-11-17-pipeline-stage-0-1-migration.md) | completed |
| 2026-11-17 | [原文事实链切管评审](active/2026-11-17-source-fact-chain-cutover-review.md) | completed |
| 2026-11-18 | [Pipeline 阶段 2 迁移实施记录：AgentScope 运行时](active/2026-11-18-pipeline-stage-2-agentscope-runtime.md) | completed |
| 2026-11-18 | [Pipeline 影子验收 Runbook](active/2026-11-18-pipeline-shadow-acceptance-runbook.md) | reference |
| 2026-11-19 | [架构文档对齐 SPEC](active/2026-11-19-arch-doc-alignment-spec.md) | completed |
| 2026-11-19 | [runs 重命名 SPEC](active/2026-11-19-runs-rename-spec.md) | completed |
| 2026-11-19 | [skills 一 agent 一包 SPEC](active/2026-11-19-skills-per-agent-spec.md) | completed |
| 2026-11-20 | [agents 迁入 pipeline SPEC](active/2026-11-20-move-agents-into-pipeline-spec.md) | completed |
| 2026-11-20 | [移除 legacy runtime SPEC](active/2026-11-20-remove-legacy-runtime-spec.md) | completed |
| 2026-11-22 | [agents 门户化 + 确定性能力下沉 SPEC](active/2026-11-22-agents-portal-split-spec.md) | completed |
| 2026-11-24 | [API v2 设计](active/2026-11-24-api-v2-design.md) | completed |

### 结论与决策契约

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-11-16 | [确认性下一步决策 R1](active/2026-11-16-confirmatory-next-decisions-r1.md) | reference |
| 2026-11-16 | [PMC HTML 复核模块指南](active/2026-11-16-pmc-html-recheck-module-guide.md) | reference |
| 2026-11-17 | [Case bank R6 完整性审计 R1](active/2026-11-17-case-bank-r6-integrity-audit-r1.md) | reference |
| 2026-11-17 | [确认性就绪状态 R32](active/2026-11-17-confirmatory-readiness-status-r32.md) | reference |
| 2026-11-17 | [总体优越性决策契约 R1](active/2026-11-17-overall-superiority-decision-contract-r1.md) | reference |
| 2026-11-17 | [统一多维证据矩阵 R5](active/2026-11-17-unified-multidimensional-evidence-matrix-r5.md) | reference |
| 2026-11-14 | [多语种总体优越性协议](active/2026-11-14-multilingual-overall-superiority-protocol.md) | reference |
| 2026-11-24 | [Strict Product6 帧功效诊断 R1](active/2026-11-24-strict-product6-frame-power-diagnostic-r1.md) | reference |
| 2026-11-25 | [Strict Product6 源修正预检模块指南](active/2026-11-25-strict-product6-source-corrected-preflight-module-guide.md) | reference |
| 2026-11-30 | [Scope Review Credit-Recovery Manifest](active/2026-11-30-scope-credit-recovery/README.md) | reference |

### 基准测试与数据

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-12-06 | [414 独立确认簇抽样框协议 R1](active/2026-12-06-confirmatory-frame-414-r1.md) | in-progress |
| 2026-12-03 | [统一专家金标准与多语种证据验证 R1](active/2026-12-03-unified-expert-gold-standard-r1.md) | in-progress |
| 2026-12-03 | [多语种双语可见性统计报告 R2](active/2026-12-03-paired-visibility-100-article-statistical-report-r2.md) | in-progress |
| 2026-12-03 | [Paired-visibility local source ledger](active/2026-12-03-paired-visibility-local-source-ledger-module-guide-r1.md) | in-progress |
| 2026-12-03 | [Paired-visibility source integrity and replacement queues](active/2026-12-03-paired-visibility-source-integrity-module-guide-r1.md) | in-progress |
| 2026-12-02 | [ACMG 多语种研究方向调整 R2](active/2026-12-02-acmg-multilingual-research-direction-r2.md) | in-progress |
| 2026-12-02 | [多语种双语证据可见性 100 篇审计 R1](active/2026-12-02-paired-visibility-100-article-audit-r1.md) | in-progress |
| 2026-12-02 | [Paired Visibility Pre-screen Scripts](active/2026-12-02-paired-visibility-pre-screen-module-guide-r1.md) | in-progress |
| 2026-11-30 | [Scope Review Credit-Recovery Manifest](active/2026-11-30-scope-credit-recovery/README.md) | in-progress |
| 2026-11-17 | [Pipeline 阶段 0–1 迁移实施记录](active/2026-11-17-pipeline-stage-0-1-migration.md) | in-progress |
| 2026-11-18 | [Pipeline 阶段 2 迁移实施记录：AgentScope 运行时](active/2026-11-18-pipeline-stage-2-agentscope-runtime.md) | in-progress |
| 2026-06-29 | [Evidence DB Field Model Implementation Plan](active/2026-06-29-evidence-db-field-model-plan.md) | in-progress |
| 2026-06-15 | [ClinGen + ClinVar Fused Benchmark Dataset Plan](active/2026-06-15-clingen-clinvar-fused-benchmark-dataset-plan.md) | in-progress |
| 2026-06-14 | [Traceability Metrics Guide](active/2026-06-14-traceability-metrics-guide.md) | reference |

### 发布与运维

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-10-22 | [云上 PG 建库 / 全量引导 / 增量同步 SOP](active/2026-10-22-cloud-pg-sync-sop.md) | in-progress |
| 2026-08-01 | [dev → prod 数据库同步 Runbook](active/2026-08-01-dev-to-prod-sync-runbook.md) | superseded |
| 2026-06-25 | [Lingua Seeker v1.0.0 Release Checklist](active/2026-06-25-v1-release-checklist.md) | in-progress |
| 2026-06-27 | [Backend Host Deployment Guide](active/2026-06-27-backend-host-deployment-guide.md) | reference |
| 2026-06-23 | [Environment Consistency Standard](active/2026-06-23-environment-consistency.md) | reference |

### 架构参考

| 日期 | 标题 | 状态 |
|------|------|------|
| — | [APP_FLOW](active/APP_FLOW.md) | reference |
| — | [BACKEND_STRUCTURE](active/BACKEND_STRUCTURE.md) | reference |
| — | [FRONTEND_GUIDELINES](active/FRONTEND_GUIDELINES.md) | reference |
| — | [IMPLEMENTATION_PLAN](active/IMPLEMENTATION_PLAN.md) | reference |
| — | [Methods: Literature Filtering](active/methods_literature_filtering.md) | reference |
| — | [Phase Workflow Overview](active/phase_workflow_overview.md) | reference |
| — | [TECH_STACK](active/TECH_STACK.md) | reference |

### 用户指南

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-07-02 | [Evidence DB 与审核标注使用指南](active/2026-07-02-evidence-db-and-audit-user-guide.md) | reference |

完整列表见本目录源文件。

## 计划中工作

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-11-17 | [Pipeline 技术栈替换：LangGraph + AgentScope + ReMe](planned/2026-11-17-pipeline-agentscope-reme-migration.md) | planned（r2：含 skills/mcp/tools 领域层目录划分） |

## 归档计划

| 日期 | 标题 | 状态 |
|------|------|------|
| 2026-11-16 | [Pipeline Phase 3 切换为原文事实链](archive/plans/2026-11-16-source-fact-chain-pipeline-cutover.md) | completed |
| 2026-08-31 | [ACMG 多语种案例分析方法快照](archive/plans/2026-08-31-acmg-case-analysis-methodology-superseded.md) | superseded |
| 2026-08-28 | [GIM 模型面板诊断包概念](archive/plans/2026-08-28-gim-model-panel-diagnostic-archive.md) | completed |
| 2026-07-25 | [GraphRAG 集成方案](archive/plans/2026-07-25-graphrag-integration.md) | completed |
| 2026-07-01 | [Semantic Word Alignment Design](archive/plans/2026-07-01-semantic-word-alignment-design.md) | completed |
| 2026-07-01 | [Semantic Word Alignment Implementation Plan](archive/plans/2026-07-01-semantic-word-alignment-plan.md) | completed |
| 2026-06-20 | [Variant ID Guarantee Plan](archive/plans/2026-06-20-variant-id-guarantee-plan.md) | completed |
| — | [PRD — LinguaSeeker](archive/plans/PRD.md) | completed |

## 图表

| 文件 | 内容 |
|------|------|
| [phase1.mmd](diagrams/phase1.mmd) | Phase 1：文献获取、解析 |
| [phase2.mmd](diagrams/phase2.mmd) | Phase 3 原文事实链（分窗→抽取→核验→事实英译→双语行） |
| [phase3.mmd](diagrams/phase3.mmd) | Phase 3：实体标准化、知识对齐 |
| [phase4.mmd](diagrams/phase4.mmd) | Phase 4：证据可视化、专家反馈 |

## 模块 README 索引

每个 `backend/` 模块都有自己的 `README.md` 开发者指南。关键模块：

- **[backend/app/](../backend/app/README.md)** — FastAPI 应用入口
- **[backend/src/runs/](../backend/src/runs/README.md)** — 一次 run 的运行时外壳（runner、dispatcher、状态持久化）
- **[backend/src/api/](../backend/src/api/README.md)** — HTTP 边界、依赖注入
- **[backend/src/core/](../backend/src/core/README.md)** — 垂直功能切片
- **[backend/src/dao/](../backend/src/dao/README.md)** — 持久化层
- **[backend/libs/](../backend/libs/README.md)** — 本地共享库（config-loader、lit-acquisition 源码）
