# 多语种双语可见性统计报告 R2

**Status:** in-progress  
**Created:** 2026-12-03

## 当前分析范围

来源库存已经达到冻结配额：中文 34 篇、西班牙语 33 篇、葡萄牙语 33 篇，共 100 篇。来源哈希、出版物身份和冻结范围内的重复签名检查均通过。

替补文章完成后，100/100 篇文章均有 reviewer A、reviewer B 和独立仲裁回执。替换映射、来源哈希、英文层和患者/家系/队列去重均已重新核验。

## 主要终点

终点定义为：母语原文支持的病例、家系、队列或变异事实，在同篇文章的英文可见层中被仲裁为 `not_located_in_layer`。英文可见层只包括同记录英文摘要、标题、关键词或翻译子文章，不代表全球英文文献缺失。

在 100 篇确认性文章中，纳入 3,126 条具有明确患者、家系或队列链接的主事实：

| 指标 | 结果 |
| --- | ---: |
| 母语支持事实 | 3,126 |
| 母语支持且英文层未呈现 | 1,662 |
| 英文层呈现但母语不支持 | 0 |
| 母语独有比例（按事实） | 53.17% |
| 文章聚类平均母语独有比例 | 50.95% |
| 文章聚类比例 95% bootstrap CI | 44.56%–57.17% |
| 文章聚类配对差异 | 1.90% |
| 文章聚类配对差异 95% bootstrap CI | −10.81%–14.65% |

文章聚类 sign-flip 检验相对于预设 δ=15% 的 Monte Carlo `p < 1 × 10^-5`（20,000 次 bootstrap、100,000 次 sign-flip，固定种子）。事实级 McNemar 的精确概率低于浮点可表示范围，记录为 `p < 2^-1662`。配对差异相对于 0 的 sign-flip `p = 0.770`，因此不能把“母语事实存在而英文层未呈现”扩展解释为所有事实的总体存在率差异。

## 可复核文件

- `benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_confirmatory_statistics_r1.json`
- `benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_fact_packets_100_r1.json`
- `benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_fact_reviews_100_r1/`
- `benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_confirmatory_gate_audit_r1.json`
- `benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_patient_cohort_dedup_adjudication_r1.json`
- `benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_100_article_inventory_integrity_audit_r1.json`

## 限制

- 统计分母为 100 篇完成双审和仲裁的文章；10 篇初始非病例/非主事实来源已由冻结缓冲池替换，并保留替换映射。
- 当前来源来自定向补位和本地可访问全文，不能估计所有语种遗传病例文献的总体分布。
- 去重审计确认了出版物身份唯一、来源哈希唯一和冻结范围内无共享变异签名；无法证明不同出版物绝不包含同一患者，残余不确定性已保留在去重报告中。
- ACMG 重分类未作为主要终点，也未由本报告推断。
- `confirmatory_admission=true` 仅适用于限定的“同篇英文可见层”终点；不表示全球英文文献缺失，也不表示 ACMG 已完成重分类。
