# Native-v3 实施记录归档

> 2026-09 – 2026-10 原生多语种 v3 的进度、可行性与发布跟踪。
> 阶段已收口，源码事实链接管了原生抽取路径（见 `docs/active/2026-11-17-source-fact-chain-cutover-review.md`）。

## 文件

| 文件 | 内容 |
|---|---|
| `2026-09-27-native-v3-progress.md` | v3 实施进度总表（最后更新 2026-10-29） |
| `2026-10-15-native-v3-bio-and-test-readiness.md` | BIO 开发可行性与 Rett 测试来源准备 |
| `2026-10-23-native-v3-next-stage-tasks.md` | 发布 05 执行跟踪（最后更新 2026-10-31） |
| `2026-10-29-native-source-fact-translation/` | 原生源事实翻译的专项设计与产物 |

## 当前替代

- 抽取与翻译的生产路径：`src/pipeline/skills/extraction`（原文事实链）+ `src/pipeline/skills/translation`
- 阶段边界与迁移记录：`docs/active/2026-11-17-pipeline-stage-0-1-migration.md`、`2026-11-18-pipeline-stage-2-agentscope-runtime.md`
