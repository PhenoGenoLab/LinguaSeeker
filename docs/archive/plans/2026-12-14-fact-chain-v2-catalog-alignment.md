# Fact Chain v2 字段对齐、中文金标覆盖增强与灰度上线记录

**日期**：2026-12-14  
**分支**：`feat/fact-chain-v2-aligned` → `dev`

## 1. 核心架构与对齐策略

- **23 字段全量保留 + 目录显式映射**：保留 `FIELD_MODES_V2` 全部 23 个字段 id（向后兼容）；在 `backend/src/core/tools/extraction/domain/catalog.py` 保持原有 166 项不变的基础上新增 12 项（总数 178），通过 `FACT_CHAIN_V2_TO_CATALOG_FIELD_ID` 显式映射 5 个等价旧名，并以 `FieldCatalogAlignmentError` 防止新增字段漂移。
- **按 run 驱动的白名单**：`core.py` 的 `allowed_field_ids` 改为必填参数，移除全局默认白名单；未知字段记 `unknown_field` rejection，不抛异常、不静默丢弃。
- **投影显式标记 `unresolved`**：删除 `projection.py` 中伪造类目名的 fallback，未知字段显式标记 `category = "unresolved"` 与 `unresolved_field:<id>`。
- **提示词内容哈希派生**：新增 `extract_skill_v2/SKILL.md`，版本号由 `sha256_text(...)[:12]` 自动派生。
- **默认开关与回滚**：`deploy/backend/config/defaults/main.yaml` 与 `backend/src/core/config.py` 默认切为 `"v2"`；设置环境变量 `FACT_CHAIN_FIELD_REGISTRY=v1` 并重启 worker 即可瞬时回滚。

## 2. 中文金标覆盖与英文精确率门禁

在离线规则抽取 + 假 Provider 路径下整合了中文叙事规则（`rules/narrative.py`，覆盖影像、病理、非重叠治疗与随访/疗效），并修复了紧邻 HGVS 碱基的中文合子状态匹配（如 `c.4306C>T杂合`）：

- **5 篇中文金标（102 条人工标注，6 类）**：v1 `typed` 7/102（6.9%）→ v2 `typed` **36/102（35.3%，in-schema 37.5%）**，`quote` 命中 **52/102（51.0%）**；`unresolved = []`。
- **4 篇英文样例**：`case_report_clingen_010`（14 条）、`sequencing_en_6_1`（11 条，无重复基因名噪声）、`functional_en_3_1`（0 条）、`unclassified_en_1_0`（0 条），无通用百分比或设备运行天数误抽。

## 3. 门禁与回滚实测命令

```bash
cd backend
# 1. 全量相关回归与代码规范
uv run pytest tests/core/tools/fact_chain tests/pipeline tests/core/source_fact_chain \
  tests/runs/test_fact_chain_adapter.py tests/core/tools/extraction \
  tests/api/test_fact_chain_api.py tests/api/test_wiring_config.py -q
uv run ruff check

# 2. 三进程真实配置加载回滚演练（默认 v2 -> v1 -> 恢复 v2）
env -u FACT_CHAIN_FIELD_REGISTRY uv run python -I scripts/fact_chain_rollback_drill.py --expected v2
FACT_CHAIN_FIELD_REGISTRY=v1 uv run python -I scripts/fact_chain_rollback_drill.py --expected v1
env -u FACT_CHAIN_FIELD_REGISTRY uv run python -I scripts/fact_chain_rollback_drill.py --expected v2
```
