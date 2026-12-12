# Documentation Index

> 项目文档按生命周期组织。`active/` 只放**今天仍会改变决定**的文档；其余进 `archive/`，归档只保留结论与关键节点，不保留逐轮过程。

## 目录结构

```text
docs/
├── active/                  # 在推进或作为当前依据的文档（16 篇）
├── planned/                 # 待实施计划（1 篇）
├── codereview/              # 活跃代码审查
├── diagrams/                # Mermaid 流程图（phase1–phase4）
├── templates/               # plan.md、codereview.md 模板
└── archive/
    ├── plans/               # 已完成/被取代的实施计划 + README 索引
    ├── codereview/          # 已解决审查（每分支只留最后一轮）+ README 索引
    ├── status/              # 确认性就绪 R1–R31 汇总表（原 31 个文件已合并）
    ├── research-2026-11/    # 2026-11 研究方向、决策契约、抽样与就绪快照
    ├── exploratory-2026-11/ # 探索性审计（修订链只留最新一轮）+ README 索引
    ├── specs-2026-11/       # 管线架构迁移 SPEC 与旧架构文档
    ├── papers-notes/        # 论文归属与图表切分底稿
    ├── native-v3/           # native-v3 阶段记录
    ├── papers/              # 论文级证据留痕（见下「大体积载荷」）
    ├── deprecated-modules/  # 已移除模块的 README
    ├── lesson_archive_20260701.md
    └── progress_archive_20260701.md
```

## 分类规则

| 触发条件 | 从 | 到 |
|---|---|---|
| 开始实施计划 | `planned/` | `active/` |
| 计划完成 / 合并 / 被取代 | `active/` | `archive/plans/` |
| 代码审查解决 | `codereview/` | `archive/codereview/`（同分支只留最后一轮） |
| 结论被新协议取代，或只是一轮迭代产物 | `active/` | `archive/<theme>/`，主题 README 记一行结论 |
| 阶段实施记录收尾 | `active/` | `archive/specs-<ym>/` |
| 研究协议被冻结版取代 | `active/` | `archive/research-<ym>/` |

### 精简规则（写入前先问）

**它今天还会改变某个决定吗？** 不会，就不要新建文件。

| 情况 | 处理 |
|---|---|
| 某一轮的审计/合成/矩阵产物 | 不新建；结论并入主题文档或决策契约 |
| 同一主题 `-rN` 修订链 | 只留最新一轮，旧轮次删除；新增内容记在主题 README 表里 |
| 同一审查多轮 pass | 只留最后一轮（其 Resolution 表已覆盖前轮逐条问题） |
| 逐轮状态快照（R1–R31 之类） | 合并成一张「轮次 / 新增 / 门槛」表 |
| 计划正文里的长代码/补丁块 | >25 行折叠为占位，保留首行；原文见 git 历史 |
| 一次性数值快照 | 标注「当时快照，不作为当前评测结果」 |
| 结论仍需引用 | 留在 `active/`，状态标 `reference` |

## 待实施计划

| 日期 | 文档 | 状态 |
|---|---|---|
| 2026-12-12 | [Fact Chain 确定性改造执行计划](planned/2026-12-12-fact-chain-deterministic-reform-plan.md) | planned |

> 开始实施时移入 `active/`；完成合并后移入 `archive/plans/`。

## 命名规范

新文档使用 `YYYY-MM-DD-<kebab-case-description>.md`，头部必带：

```markdown
**Status:** in-progress | reference | completed | superseded
**Created:** YYYY-MM-DD
```

## 大体积载荷（archive/papers）

`archive/papers/` 下有 396 个证据交付目录，共 170 MB 非 Markdown 载荷（JSON/CSV/日志/PDF/代码快照）。

- 每个目录的载荷已打包为 `<dir>/payload.tar.zst`（zstd -19，合计 22 MB），`.md` 记录保持可读。
- 清单与每个包的 SHA-256 见 [`archive/payload-compression-2026-12-08.json`](archive/payload-compression-2026-12-08.json)。
- 还原单个目录：`tar --use-compress-program=unzstd -xf <dir>/payload.tar.zst -C <dir>`。
- 该目录整体在 `.gitignore`（`**/papers/*`）中，只随工作树保留，不入库。

## 活跃文档

### 研究方向与确认性设计（主终点）

| 日期 | 文档 | 状态 |
|---|---|---|
| 2026-12-06 | [414 独立确认簇抽样框协议 R1](active/2026-12-06-confirmatory-frame-414-r1.md) | in-progress |
| 2026-12-03 | [统一专家金标准与多语种证据验证 R1](active/2026-12-03-unified-expert-gold-standard-r1.md) | in-progress |
| 2026-12-02 | [ACMG 多语种研究方向调整 R2](active/2026-12-02-acmg-multilingual-research-direction-r2.md) | in-progress |

### 100 篇可见性审计与其工具

| 日期 | 文档 | 状态 |
|---|---|---|
| 2026-12-03 | [可见性统计报告 R2](active/2026-12-03-paired-visibility-100-article-statistical-report-r2.md) | in-progress |
| 2026-12-02 | [100 篇审计 R1](active/2026-12-02-paired-visibility-100-article-audit-r1.md) | in-progress |
| 2026-12-03 | [local source ledger 模块指南](active/2026-12-03-paired-visibility-local-source-ledger-module-guide-r1.md) | reference |
| 2026-12-03 | [来源完整性与补位队列](active/2026-12-03-paired-visibility-source-integrity-module-guide-r1.md) | reference |
| 2026-12-02 | [Pre-screen 脚本](active/2026-12-02-paired-visibility-pre-screen-module-guide-r1.md) | reference |

### 平台与运维

| 日期 | 文档 | 状态 |
|---|---|---|
| 2026-11-24 | [API v2 设计](active/2026-11-24-api-v2-design.md) | reference（已挂载 `/api/v2`） |
| 2026-10-22 | [云上 PG 建库 / 同步 SOP](active/2026-10-22-cloud-pg-sync-sop.md) | reference |
| 2026-06-27 | [后端主机部署指南](active/2026-06-27-backend-host-deployment-guide.md) | reference |
| 2026-06-23 | [跨服务环境一致性规范](active/2026-06-23-environment-consistency.md) | reference（AGENTS.md §28 引用） |
| 2026-07-02 | [Evidence DB 与审核标注使用指南](active/2026-07-02-evidence-db-and-audit-user-guide.md) | reference |

### 架构与管线参考

| 文档 | 状态 |
|---|---|
| [phase_workflow_overview](active/phase_workflow_overview.md) | reference（五阶段现状） |
| [methods_literature_filtering](active/methods_literature_filtering.md) | reference（论文 Methods 素材） |
| [2026-06-14 Traceability Metrics Guide](active/2026-06-14-traceability-metrics-guide.md) | reference |

旧的 `TECH_STACK` / `BACKEND_STRUCTURE` / `FRONTEND_GUIDELINES` / `APP_FLOW` / `IMPLEMENTATION_PLAN`
描述的是 Next.js 前端与四阶段管线，与当前 Vite + React 与 `pipeline/graph|skills` 结构不符，已移入
[`archive/specs-2026-11/`](archive/specs-2026-11/)，不再作为依据；当前架构权威来源是 `AGENTS.md` 与各模块 `README.md`。

## 归档索引

| 目录 | 内容 | 索引 |
|---|---|---|
| [`archive/plans/`](archive/plans/) | 102 份实施计划（2026-05 → 2026-12） | [README](archive/plans/README.md) |
| [`archive/codereview/`](archive/codereview/) | 15 份已解决审查（含 2026-11 事实链切流审查） | [README](archive/codereview/README.md) |
| [`archive/status/`](archive/status/) | 确认性就绪 R1–R31 汇总 | [README](archive/status/README.md) |
| [`archive/research-2026-11/`](archive/research-2026-11/) | 研究方向、决策契约、抽样框与就绪快照 | 目录内文件 |
| [`archive/exploratory-2026-11/`](archive/exploratory-2026-11/) | 94 份探索性审计（修订链已折叠） | [README](archive/exploratory-2026-11/README.md) |
| [`archive/specs-2026-11/`](archive/specs-2026-11/) | 管线迁移 SPEC + 旧架构文档 | 目录内文件 |
| [`archive/papers-notes/`](archive/papers-notes/) | 论文图表/数字归属切分 | 目录内文件 |
| [`archive/native-v3/`](archive/native-v3/) | native-v3 阶段记录 | [README](archive/native-v3/README.md) |
| [`archive/papers/`](archive/papers/) | 论文级证据留痕（载荷已压缩） | [payload-compression-2026-12-08.json](archive/payload-compression-2026-12-08.json) |
| [`archive/deprecated-modules/`](archive/deprecated-modules/) | 已移除模块 README | 目录内文件 |

## 图表

| 文件 | 内容 |
|---|---|
| [phase1.mmd](diagrams/phase1.mmd) | Phase 1：文献获取、解析 |
| [phase2.mmd](diagrams/phase2.mmd) | Phase 3 原文事实链（分窗→抽取→核验→事实英译→双语行） |
| [phase3.mmd](diagrams/phase3.mmd) | Phase 3：实体标准化、知识对齐 |
| [phase4.mmd](diagrams/phase4.mmd) | Phase 4：证据可视化、专家反馈 |

## 模块 README 索引

每个 `backend/` 模块都有自己的开发者指南：

- **[backend/app/](../backend/app/README.md)** — FastAPI 应用入口
- **[backend/src/runs/](../backend/src/runs/README.md)** — 一次 run 的运行时外壳
- **[backend/src/api/](../backend/src/api/README.md)** — HTTP 边界、依赖注入
- **[backend/src/core/](../backend/src/core/README.md)** — 配置、共享工具、适配器
- **backend/src/pipeline/** — 编排（`graph/`）与 skills（`skills/`），无独立 README
- **[backend/src/dao/](../backend/src/dao/README.md)** — 持久化层
- **[backend/libs/](../backend/libs/README.md)** — 本地共享库
