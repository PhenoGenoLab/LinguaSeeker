# 2026-11 探索性审计归档索引

> 2026-11 期间的多语种病例发现、单篇审计、候选合成与恢复试验记录。
> 这些是一次性探索过程，结论已被后续的统一金标（2026-12）与确认抽样框取代。

> 归档于 2026-12-08。修订链（`-r1..-rN`）只保留最新一轮，被取代的轮次已删除（可从 git 历史恢复）；
> 各轮新增内容在下方表格中逐条记录。

## 为什么归档

这批文档是 63 轮“多语种 vs 英文”穷举式审计的逐轮产物：单篇记录、候选矩阵、恢复试验、跨语种比对。它们记录了**过程**，不再构成当前决策依据：

- 当前方向见 [`2026-12-02-acmg-multilingual-research-direction-r2.md`](../../active/2026-12-02-acmg-multilingual-research-direction-r2.md)
- 金标准与准入见 [`2026-12-03-unified-expert-gold-standard-r1.md`](../../active/2026-12-03-unified-expert-gold-standard-r1.md)
- 抽样框与门禁见 [`2026-12-06-confirmatory-frame-414-r1.md`](../../active/2026-12-06-confirmatory-frame-414-r1.md)
- 2026-11 的就绪状态与决策契约见 [`../research-2026-11/`](../research-2026-11/)

## 结论沉淀

这批审计的净结论只有几条，其余为证据留痕：

| 结论 | 出处 |
|---|---|
| 语言独占的患者/变异增量接近 0；非英文全文主要是英文摘要已覆盖的内容 | `../research-2026-11/2026-11-16-confirmatory-next-decisions-r1.md`、`../research-2026-11/2026-11-17-overall-superiority-decision-contract-r1.md` |
| 单篇审计必须区分「引句可定位」与「支持该病例事实」 | 各单篇 `*-audit-r1.md` 的结论段 |
| 部分语种 OD/会议摘要存在误命中与转录本冲突 | `2026-11-15-eif2b5-spanish-fulltext-candidate-r1.md` |
| 恢复路径（PMC HTML / 出版方 PDF / 作者存档）优先级 | `2026-11-17-provider-native-round3-direct-pdf-recovery-r1.md` |
| 确认性样本仍需统一金标，不能直接取用校准集 | `../research-2026-11/2026-11-17-confirmatory-readiness-status-r32.md` |

## 修订链（只保留最新一轮）

| 主题 | 保留 | 已删除轮次 |
|---|---|---|
| `2026-11-16-multilingual-discovery-summary` | `2026-11-16-multilingual-discovery-summary-r14.md` | r13 |
| `2026-11-16-multilingual-overall-candidate-synthesis` | `2026-11-16-multilingual-overall-candidate-synthesis-r11.md` | r5, r6, r7, r8, r9, r10 |
| `2026-11-17-descriptive-language-comparison` | `2026-11-17-descriptive-language-comparison-r2.md` | r1 |
| `2026-11-17-english-recovery-case-matrix` | `2026-11-17-english-recovery-case-matrix-r6.md` | r1, r2, r3, r4, r5 |
| `2026-11-17-english-unresolved-pmid-probe` | `2026-11-17-english-unresolved-pmid-probe-r2.md` | r1 |
| `2026-11-17-multilingual-case-matrix` | `2026-11-17-multilingual-case-matrix-r13.md` | r6, r7, r8, r9, r10, r11, r12 |
| `2026-11-17-multilingual-r13-review-queue` | `2026-11-17-multilingual-r13-review-queue-r3.md` | r1, r2 |
| `2026-11-17-multilingual-round2-open-fulltext-recovery` | `2026-11-17-multilingual-round2-open-fulltext-recovery-r6.md` | r1, r2, r3, r4, r5 |
| `2026-11-17-multilingual-vs-english-inventory-comparison` | `2026-11-17-multilingual-vs-english-inventory-comparison-r4.md` | r1, r2, r3 |
| `2026-11-17-portuguese-recovered-case-matrix` | `2026-11-17-portuguese-recovered-case-matrix-r5.md` | r3, r4 |
| `2026-11-17-spanish-recovered-case-matrix` | `2026-11-17-spanish-recovered-case-matrix-r4.md` | r2, r3 |

## 分组

| 组 | 数量 | 说明 |
|---|---|---|
| `multilingual-*` | 64 | 多语种病例矩阵、候选合成、恢复轮次、双向可见性比对 |
| `english-*` | 23 | 英文案例库、恢复队列与对照审计 |
| 单语种（`portuguese-*`/`spanish-*`/`chinese-*`） | 22 | 单语种单篇审计与恢复记录 |
| 特定来源（`orphanet-*`/`imrpress-*`/`provider-*`） | 7 | 特定来源的发现与访问试验 |
| 其他 | 12 | 补充矩阵、诊断、描述性语言比对 |

## 使用方式

需要复算某条历史结论时，按文件名日期定位；正文中的数值均为当时快照，不随管线演进更新。
不要引用本目录文件的数字作为当前评测结果。
