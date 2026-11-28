# Strict Product 6 source-corrected preflight

**Status:** in-progress  
**Created:** 2026-11-25  
**Completed:** —  
**PR:** not applicable

该模块在确认性检索前重建来源暴露修订后的离线研究工件。它保留原题目 ID，删除已知 GJB2/Connexin-26 暴露题，重新生成查询模板、缺失合同、协议快照和门禁状态；所有 provider 记录均保持 `not_run`。

## 运行

```bash
uv run python benchmark/experiments/acmg_multilingual/overall_design/build_strict_product6_source_corrected_preflight_20261125_r1.py
```

脚本拒绝覆盖已有输出。运行前应确认目标输出不存在，或复制脚本并更新版本号。

## 数据流

```text
214-question working frame
        │  remove ORPHA 494/2202
        ▼
212-question source-corrected frame
        ├── 4 language templates × 5 providers = 4,240 not-run records
        ├── 5% operational target + 10% admission cap
        ├── N=212 C3 planning parameters
        └── protocol / independence / overlap / preflight snapshots
```

## 主要输出

| 输出 | 用途 |
| --- | --- |
| `candidate_frames/strict_product6_independent_residual_20261125_r1.tsv` | 212 题工作框，保留原 `p6i1_*` ID |
| `manifests/strict_product6_query_template_dry_run_20261125_r1.json` | 语言模板和 provider 记录 |
| `manifests/strict_product6_question_level_missingness_contract_20261125_r2.json` | 5%运行目标与10%准入上限 |
| `manifests/strict_product6_confirmatory_sample_20261125_r1.json` | 固定种子 SRS：200题最终样本、188题嵌套中期样本、12题未抽中保留框 |
| `manifests/strict_product6_sample_query_manifest_20261125_r1.json` | 4,000 条样本级 provider 记录；3,760 条中期、240 条扩展，全部未执行 |
| `manifests/strict_product6_c3_finite_frame_type1_audit_20261125_r1.json` | 固定有限框 C3 型 I 错误上界证明 |
| `manifests/strict_product6_c3_power_mc_20261125_r1.json` | 精确学生化 C3 规划功效敏感性 |
| `protocol_snapshot_strict_product6_independent_sample_frozen_20261125_r3.json` | 212题框、样本分配和协议哈希 |
| `manifests/strict_product6_preflight_gate_20261125_r19.json` | 最新门禁汇总；检索保持关闭 |

## 重要约束

- 不得把 `not_run` provider 记录当作检索阴性。
- 5% 是操作目标，10% 是准入上限；两者不改变主要统计规则。
- N=212 的 C3 参数只做规划敏感性。英文对照、双审阅、独立仲裁和精确学生化校准通过前，不得启动确认性检索。

## 验证

```bash
uv run ruff check benchmark/experiments/acmg_multilingual/overall_design/build_strict_product6_source_corrected_preflight_20261125_r1.py
uv run pytest -q tests/overall_design
```

## C3 型 I 审计与功效敏感性

`audit_strict_product6_c3_finite_frame_type1_20261125_r1.py` 对零假设下总分上界 `floor(212 × 0.25)=53` 的全部整数样本和枚举最小可达样本方差。中期和最终学生化 z 上界分别约 2.883、2.015，低于 C3 边界 3.269、2.248，因此当前固定题框型 I 错误上界为 0。该证明依赖每题整数端点 0–6、主分析将未决题记为0以及固定 212 题框。

`simulate_strict_product6_c3_power_20261125_r1.py` 用 50,000 次嵌套无放回模拟估计当前学生化规则在合成均值约0.35和不同未决情景下的功效敏感性。结果是规划诊断，不是观测显著性；它不能替代独立审阅、英文对应或来源核验。

`simulate_strict_product6_exact_lower_bound_20261125_r1.py` 仍保留为未采纳的备选精确下界规则，不替换当前 C3。

当前 200/188 SRS 分配已在任何新题输出前固定；确认性检索仍需等待英文对应和 reviewer/仲裁能力门通过。
