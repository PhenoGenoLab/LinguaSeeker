# 严格 Product 6 框与功效敏感性诊断 R1

**Status:** in-progress  
**Created:** 2026-11-24  
**Completed:** —  
**PR:** none

## 目的

继续评估多语种文献是否能增加支持 ACMG 审阅的家系分离、等位基因相位、变异特异功能检测、疾病相关表型/影像、纵向随访和定量生化/实验室证据。当前阶段校正确认性问题框并在真实候选框大小下重算设计敏感性。这里的维度增量是审阅辅助终点，不代表系统自动改变 ACMG 分类。

## 框定义校正

先前宽口径暴露筛后集合有 294 个 ORPHA 代码，但它是 Product 6、严格/低层级 GenCC 扩展的并集，不能整体称为 Product 6。与权威 `orphanet_assessed_germline_hpo_frame.tsv` 交叉后，严格 Product 6 assessed disease-causing germline association ∩ Product 4 HPO 残余框为 **264 题**；其余 **30 题**不属于该严格 estimand，已从此框排除。

完整题目枚举和哈希：

- `benchmark/experiments/acmg_multilingual/overall_design/candidate_frames/strict_product6_residual_20261124_r1.tsv`
- `benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_residual_frame_20261124_r1.json`

这个集合仍只是保守历史文本/别名屏查后的候选残余，不是源级“未暴露”证明。PDF/OCR、基因/变异别名、provider 历史、候选来源核验和独立双审仍需完成。当前没有确认性检索授权。

随后核对发现，264 题中的 30 题已经进入 `exploratory_alias_survivor_pilot_20261124_r1`，并执行了英/西/葡/中文回退查询；这些题不能再进入独立确认性分母。严格 Product 6 的保守独立残余因此为 **234 题**。

对 264 题恢复 Product 6 关联基因、官方名称和同义词后，覆盖既有候选包、发现目录和英文执行目录的分块精确扫描得到 37 个基因词暴露线索（查询字段 17 个代码，标题字段 32 个代码，去重 37 个；与试点重叠 17 个）。这些线索不能自动等价于实质性审阅，但按保守独立框排除后，工作上界为 **214 题**。首次一次性 `rg` 因参数长度超过 `ARG_MAX` 失败，已改为每批 400 个文件的可复现分块扫描；该失败不被编码为阴性。

214 题的独立残余枚举：

- `benchmark/experiments/acmg_multilingual/overall_design/candidate_frames/strict_product6_independent_residual_20261124_r1.tsv`
- `benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_independent_residual_frame_20261124_r1.json`
- 基因暴露审计：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_gene_exposure_20261124_r1.json`
- 修正后的确认性框选项：`benchmark/experiments/acmg_multilingual/overall_design/manifests/confirmatory_frame_options_20261124_r3.json`
- 基因线索人工仲裁队列：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_gene_exposure_review_queue_20261124_r1.json`；非试点 20 个线索中 6 个为直接目标信号、14 个为间接基因映射。
- 变异字符串审计与独立性门：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_variant_exposure_20261124_r1.json`、`strict_product6_independence_gate_20261124_r1.json`；2 条 HGVS 记录均落在已排除试点题，非试点变异查询线索为 0。
- 当前方案选择快照：`benchmark/experiments/acmg_multilingual/overall_design/manifests/confirmatory_frame_options_20261124_r4.json`。
- PDF/OCR 门快照：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_pdf_gate_20261124_r1.json`、`strict_product6_independence_gate_20261124_r2.json`；文本层扫描未命中 214 题，但 4 个 PDF 仍需 OCR/来源级处理。
- 最新方案选择快照：`benchmark/experiments/acmg_multilingual/overall_design/manifests/confirmatory_frame_options_20261124_r5.json`。
- 对真实扫描 PDF 完成受限 Tesseract OCR；无严格框病名/ORPHA 命中。最新独立性门 r3 和方案快照 r6 已绑定 OCR 收据；3 个错误响应仍是访问未决。
- 新建严格 214 题预检协议：`benchmark/experiments/acmg_multilingual/overall_design/protocol_snapshot_strict_product6_independent_r1.json`；同步生成 214×4 语种×5 provider 的 4,280 条离线 query 记录，D1 单模板/20 候选/20 全文上限均通过，全部 `not_run`。
- 方案选择快照已更新为 `benchmark/experiments/acmg_multilingual/overall_design/manifests/confirmatory_frame_options_20261124_r7.json`，绑定上述协议哈希并保持未授权状态。
- 预检门报告：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_preflight_gate_20251125_r1.json`。英文 occurrence 级未决诊断为 515/822=62.65%，正式问题级 B2 仍不可检验；reasoning 服务两路均 401；六维 codebook 尚未冻结。
- 最新只读健康探针仍为 HTTP 401；收据 `reasoning_service_health_retry_20251125.json`，刷新门报告为 `strict_product6_preflight_gate_20251125_r2.json`。未发送 reviewer payload。
- 最新英文恢复账本已纳入预检门 r3：2,076 条 access record 中 append-only 未决 509 条（24.52%），距 occurrence 级 10% 上限至少还需 302 条恢复；正式问题级 B2 分母仍未冻结。
- 六维 codebook 结构审查已通过，发现 PS3/BS3/PP4 跨维度复用，要求 evidence_role 防重复计分；审查报告 `acmg_dimension_codebook_structural_review_20251125_r1.json`，预检门更新为 r4，人工冻结仍未完成。
- 生成角色化 codebook 修订草案 `acmg_evidence_dimension_codebook_role_amendment_20251125_r1.json`，并将最新预检门更新为 r5；PS3/BS3/PP4 现在有明确 role 分配规则，但仍待人工 endpoint freeze。
- 生成待人工冻结的 role-aware 协议快照 `protocol_snapshot_strict_product6_independent_role_amendment_20251125_r1.json`，预检门更新为 r6；当前有效协议仍未替换，检索未授权。

## 功效敏感性

规划终点为每个问题新增、独立仲裁、来源支持且英文审阅未见的 ACMG 相关证据维度数，取值 0–6；`δ=0.25`，单侧 `α=0.0125`。合成有限总体敏感性在多组均值与可行离散度下进行，每个非 census 情景 10,000 次模拟。

| 设计敏感性 | 结果 | 限制 |
|---|---:|---|
| 固定样本 n=220，备择均值 0.35、σ≈1.2 | power 0.797，Monte Carlo 95% 区间 0.789–0.804 | 合成总体；不是观测方差 |
| 固定样本 n=220，备择均值 0.35、σ≈1.4 | power 0.696，区间 0.687–0.705 | 对离散度敏感 |
| 固定样本 n=230，备择均值 0.35、σ≈1.4 | power 0.850 | 单侧正态近似和有限总体校正；尚未加入实际缺失机制 |
| 全框 264 题尝试、10% MCAR、均值 0.35、σ≈1.4 | power 0.919 | 仅 MCAR 敏感性；访问失败/英文对应缺失可能 MNAR |
| C3 序贯，最终 n=240、备择均值 0.35、σ=1.4 | known-σ joint-normal planning power 0.922 | 若 10% 未决值按 0 处理，敏感性 power 0.555；尚未对实际离散端点做有限样本校准 |

在更保守的 214 题独立残余上，固定样本规划显示：备择均值 0.35、σ≈1.2 时 n=200 的模拟功效约 0.99；σ≈1.4 时约 0.97。C3 公式在最终 n=200、中期 n≈188、均值 0.35、σ=1.4 时约 0.956，但把 10% 未决值按 0 处理后约 0.625。对应工件为 `strict_product6_independent_power_20261124_r1.json` 和 `strict_product6_independent_sequential_20261124_r1.json`。这些高功效数字依赖假定效应、已知方差和保守排除后的有限总体，不是观测显著性。

`n=264` 的完整枚举是有限总体 census，抽样方差为零，因此不报告常规抽样功效；原来 n=500 / interim n=250 计划不能沿用。对 214 题工作框，C3 设计需重算有限总体信息比例：例如最终 n=200 时，中期 n 约为 188 才对应约 0.5 的信息比例。

机器可读工件：

- 固定样本与 MCAR 敏感性：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_power_sensitivity_20261124_r1.json`
- C3 序贯重算：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_sequential_sensitivity_20261124_r1.json`
- 独立残余固定样本：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_independent_power_20261124_r1.json`
- 独立残余 C3 序贯：`benchmark/experiments/acmg_multilingual/overall_design/manifests/strict_product6_independent_sequential_20261124_r1.json`
- 修正后的候选框方案：`benchmark/experiments/acmg_multilingual/overall_design/manifests/confirmatory_frame_options_20261124_r2.json`

这些模拟没有使用 post-hoc 探索结果估计方差，不证明总体多语种优效，也不代表已经显著。只要源级暴露审计、预先确定的最小有意义效应、English correspondence、MNAR 规则、审阅容量和最终统计实现未完成，就不能把框标为确认性或启动该框的检索。

## 下一阶段门槛

1. 完成严格 214 题工作框的历史 source/PDF/OCR、变异字符串别名和来源级暴露审计；对已排除的 50 题进行人工来源判定后，才能决定是否恢复部分题目。
2. 在不读取新检索结果前，确认是否保留 Product 6 estimand；若选择较宽 GenCC/HPO 框，明确记录 estimand 变化。
3. 用独立设计审阅选定 fixed-sample 或 C3 方案，并校准离散有界端点的零假设型 I 误差和 MNAR 界限；备择均值须有 SESOI 理由，不能为追逐显著性设定。
4. 完成 reviewer/arbitrator capacity、相同来源库与预算、英文臂可达性和 query/retrieval limits 检查后，才冻结检索清单和授权状态。
5. 检索完成后以疾病问题为抽样单位，报告六类维度、文章/来源聚类和英文可见性；ACMG code 仅作为候选审阅提示，由临床遗传审阅者判定。

## 复现与验证

```bash
uv run python benchmark/experiments/acmg_multilingual/overall_design/build_strict_product6_residual_frame_20261124_r1.py
uv run python benchmark/experiments/acmg_multilingual/overall_design/audit_strict_product6_gene_exposure_20261124_r1.py
uv run python benchmark/experiments/acmg_multilingual/overall_design/build_strict_product6_independent_residual_20261124_r1.py
uv run python benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_power_sensitivity_20261124_r1.py
uv run python benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_sequential_sensitivity_20261124_r1.py
uv run python benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_independent_power_20261124_r1.py
uv run python benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_independent_sequential_20261124_r1.py
uv run ruff check benchmark/experiments/acmg_multilingual/overall_design/build_strict_product6_residual_frame_20261124_r1.py benchmark/experiments/acmg_multilingual/overall_design/audit_strict_product6_gene_exposure_20261124_r1.py benchmark/experiments/acmg_multilingual/overall_design/build_strict_product6_independent_residual_20261124_r1.py benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_power_sensitivity_20261124_r1.py benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_sequential_sensitivity_20261124_r1.py benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_independent_power_20261124_r1.py benchmark/experiments/acmg_multilingual/overall_design/simulate_strict_product6_independent_sequential_20261124_r1.py
uv run pytest -q tests/overall_design
```

本次实验设计和统计功效 skill 只作为程序化工作流参考，不提供 ACMG 或多语种效应的经验依据：Kassis, T., Agarwal, V., He, Y., Patel, D., & Brueckner, A. M. (2026). *Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents*. arXiv:2609.00065. https://doi.org/10.48550/arXiv.2609.00065.
