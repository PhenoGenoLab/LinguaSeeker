# Fact Chain 确定性改造执行计划

**Status:** implemented (code + tests)
**Created:** 2026-12-12
**Completed:** 2026-12-12
**PR:** —

---

## 背景与目标

当前 Fact Chain（Phase 3）对每个文档窗口全量调用 LLM（GPT-5.1），基因符号、HGVS 变异、数值单位等可确定性解析的信息也经由模型提取，导致调用次数高、耗时长、证据定位精度依赖模型输出。

改造目标：**把 LLM 驱动的抽取流程，改造成确定性规则主导、LLM 补充的医学事实工程系统。**

核心约束：
- 不推翻现有 Phase 1–4 架构，增量改造
- 保留 MinerU 作为主解析链，不引入 GROBID/Camelot
- Review 服务边界不变
- 现有 37 条 SourceFact 无损迁移
- LLM 调用只收缩不新增

---

## 现有代码映射

| 层 | 文件 | 关键约束 |
|---|---|---|
| Fact Schema | `src/core/shared/tools/fact_chain/contracts.py` | `SourceFact` 有 `span_start/span_end`（quote 范围），无 `value_span`；`Subject` 只有 `KNOWN/UNKNOWN` |
| 字段白名单 | `FIELD_MODES` / `ALLOWED_FIELD_IDS`（同文件） | 6 个字段 |
| 抽取 Skill | `src/pipeline/skills/extraction/extract.py` | 全量 LLM；无 `value_span` |
| 解析层 | `src/core/tools/parsing/remote/parser.py` | 返回 `ParseResult.content_blocks`，无 `block_id` 持久化 |
| 标准化 | `src/core/tools/standardization/`（contracts + matchers） | 已有 HPO-MCP、precise、similarity 三层 |
| DB | PostgreSQL | 无 `document_blocks`、`clinical_events`、`terminology_cache` |

---

## M1：数据契约与证据定位

**验收**：37 条旧事实可无损迁移；所有事实能精确回到原文块和字符偏移。

### 1.1 `SourceFact` 增加 `value_span`

**文件**：`backend/src/core/shared/tools/fact_chain/contracts.py`

```python
# 新增字段（可选，不破坏旧数据）
value_span_start: int | None = None   # raw_value 在原文中的精确起点
value_span_end: int | None = None     # raw_value 在原文中的精确终点
offset_unit: str = "unicode_codepoint"
```

**文件**：`backend/src/core/shared/tools/fact_chain/core.py`，在 `candidate_to_fact()` 的 `_locate_needle` 调用后追加：

```python
# 在 quote 中定位 raw_value，计算 value_span
value_start = None
value_end = None
needle = raw_value.strip()
pos = quote.find(needle)
if pos >= 0 and quote.find(needle, pos + 1) < 0:   # 仅出现一次
    value_start = span_start + pos
    value_end = value_start + len(needle)
```

验证：`backend/tests/core/source_fact_chain/` 全部通过，新字段 None 时不影响旧测试。

### 1.2 `SubjectScope` 枚举

**文件**：`backend/src/core/shared/tools/fact_chain/contracts.py`

```python
class SubjectScope(str, Enum):
    CURRENT_CASE = "current_case"
    COHORT = "cohort"
    EXTERNAL_CASE = "external_case"
    GENERAL_BACKGROUND = "general_background"
    UNKNOWN = "unknown"
```

`Subject` 模型新增 `scope: SubjectScope = SubjectScope.UNKNOWN`。`SubjectStatus.UNKNOWN` 时 `scope` 强制为 `SubjectScope.UNKNOWN`（在已有 `validate_subject` validator 中加断言）。

### 1.3 `document_blocks` 数据库表

**文件**：`backend/src/dao/postgresql/models.py`（追加 SQLAlchemy model）

```python
class DocumentBlock(Base):
    __tablename__ = "document_blocks"
    __table_args__ = {"schema": "lingua_seeker"}

    block_id: Mapped[str] = mapped_column(String, primary_key=True)   # uuid
    document_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    block_index: Mapped[int] = mapped_column(Integer, nullable=False)
    block_type: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str | None] = mapped_column(Text)
    bbox: Mapped[dict | None] = mapped_column(JSONB)
    section_heading: Mapped[str | None] = mapped_column(Text)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    pipeline_version: Mapped[str] = mapped_column(String(32), nullable=False)
```

**迁移**：`database/migrations/0012_add_document_blocks.sql`

### 1.4 解析结果持久化块

**文件**：`backend/src/core/tools/parsing/service.py`，新增 `save_blocks()` 方法

逻辑：从 `ParseResult.content_blocks` 遍历 → 每个 `ContentBlock` 生成 uuid `block_id` → 批量 upsert（冲突按 `document_id + page_number + block_index` 更新）。

**新增 Repository**：`backend/src/dao/postgresql/parsing/repositories/blocks.py`

```python
class DocumentBlockRepository:
    async def upsert_blocks(self, document_id: str, blocks: list[DocumentBlock]) -> None: ...
    async def get_blocks(self, document_id: str) -> list[DocumentBlock]: ...
    async def get_block(self, block_id: str) -> DocumentBlock | None: ...
```

**验收**：
- `uv run pytest backend/tests/core/tools/parsing/test_service.py` 通过
- 新增 `backend/tests/dao/postgresql/parsing/test_blocks_repository.py`，验证 upsert 幂等性

---

## M2：确定性抽取引擎

**验收**：ABCC8、EIF2AK4、变异（NM_000352.6:c.4306C>T）、48 岁、5 个月等已知事实不调用 LLM。

### 2.1 新建目录结构

```
backend/src/core/tools/fact_chain/          ← 新建（确定性引擎主包）
    __init__.py
    contracts.py                            ← FactCandidate、RuleResult 契约
    rules/
        __init__.py
        gene.py                             ← HGNC 词典匹配
        hgvs.py                             ← HGVS 解析 + 正则
        numeric.py                          ← 年龄、孕周、时长、检验值
        medication.py                       ← INN 词典
        assertion.py                        ← 否定/推测/历史规则（葡萄牙语触发词）
        subject.py                          ← 患者主体归属
        temporal.py                         ← 时间表达式 → ISO 8601
    extraction/
        __init__.py
        rule_extractor.py                   ← 聚合所有 rules，输出 FactCandidate list
        llm_fallback.py                     ← 仅处理规则残留，调用现有 ExtractSkill
    validation/
        __init__.py
        schema_validator.py                 ← Pydantic 结构检查
        evidence_validator.py               ← quote ∈ source，raw_value ∈ quote
        value_validator.py                  ← 数值类型校验
        conflict_detector.py               ← 文献内矛盾检测
    events/
        __init__.py
        event_builder.py                   ← FactCandidate → ClinicalEvent
        timeline_builder.py                ← ClinicalEvent list → 时序关系
```

### 2.2 契约文件

**文件**：`backend/src/core/tools/fact_chain/contracts.py`

```python
@dataclass(frozen=True)
class FactCandidate:
    field_id: str
    raw_value: str
    polarity: str           # positive / negative / uncertain
    subject_scope: str      # SubjectScope 值
    subject_id: str | None
    quote: str
    extractor: str          # "rule:<rule_id>" 或 "llm"
    rule_id: str | None
    certainty: str = "asserted"

@dataclass(frozen=True)
class RuleResult:
    candidates: tuple[FactCandidate, ...]
    skipped_windows: tuple[int, ...]   # 规则完整覆盖、无需 LLM 的窗口
```

### 2.3 `rules/gene.py`

依赖：HGNC 完整数据集（`database/seeds/hgnc_complete_set.tsv`）

```
接口：
  load_hgnc_index(tsv_path: str) -> HGNCIndex     # 启动时加载，单例
  match_gene(text: str, index: HGNCIndex) -> list[GeneHit]

GeneHit:
  approved_symbol: str
  hgnc_id: str
  match_type: Literal["approved", "alias", "previous"]
  span: tuple[int, int]
```

正则先扫候选（大写字母开头 2–8 字符），再词典确认，不调用外部 API。

### 2.4 `rules/hgvs.py`

依赖：`hgvs` Python library（`uv add hgvs`）

```
接口：
  extract_hgvs_candidates(text: str) -> list[HGVSCandidate]

HGVSCandidate:
  raw: str
  hgvs_c: str | None
  hgvs_p: str | None
  transcript: str | None
  gene: str | None
  syntax_valid: bool    # hgvs library 解析成功
  span: tuple[int, int]
```

注意：`syntax_valid=True` ≠ 生物学有效，VariantValidator 校验留到 M4。

### 2.5 `rules/numeric.py`

```
提取目标：
  - 年龄：r'\b(\d+)\s*(anos?|year?s?\s+old|yo)\b'（葡萄牙+英文）
  - 孕周：r'\b(\d+)\s*semanas?\s+de\s+gestação\b'
  - 时长：r'\b(\d+)\s*(meses?|semanas?|dias?|anos?)\b'（前置上下文区分）
  - 检验值：r'(\d+(?:[.,]\d+)?)\s*(%|mmHg|m/s|km/h|UI?/[Ll]|g/d[Ll]|mg/d[Ll])'
  - DLCO、6MWD、SpO₂ 等缩写词典匹配

输出：NumericFact(field_id, raw_value, unit, normalized_value, span)
单位归一化：UCUM 代码（a=年, mo=月, %=%，m=米）
```

### 2.6 `rules/assertion.py`

葡萄牙语否定/推测/历史触发词词典（模块级常量，无外部依赖）：

```python
NEGATION_TRIGGERS_PT = frozenset(["não", "sem", "negativo", "negativa", "ausência de"])
UNCERTAINTY_TRIGGERS_PT = frozenset(["suspeita", "provável", "presuntivo", "sugere", "possível"])
HISTORICAL_TRIGGERS_PT = frozenset(["histórico de", "historico de", "prévio", "anteriormente"])
```

ConText 算法简化实现（句子级滑动窗口，向左扫 15 tokens）。medspaCy 留作 M3 可选升级。

### 2.7 `rules/subject.py`

```
逻辑：
  1. 解析器识别文档结构（Relato de Caso 节 → current_case；Discussão 节 → general_background）
  2. 节内代词映射（"a paciente"、"ela"、"o paciente" → patient-1）
  3. SubjectScope 枚举输出

接口：
  assign_subject_scope(
      sentence: str,
      section_heading: str | None,
      known_patient_mentions: list[str],
  ) -> SubjectScopeAssignment
```

### 2.8 `extraction/rule_extractor.py`

```
接口：
  RuleExtractor.extract(
      document_text: str,
      windows: list[DocumentWindow],
      blocks: list[DocumentBlock] | None = None,
  ) -> RuleResult

流程：
  for window in windows:
      candidates = []
      candidates += gene_rule.extract(window.text)
      candidates += hgvs_rule.extract(window.text)
      candidates += numeric_rule.extract(window.text)
      candidates += medication_rule.extract(window.text)
      for c in candidates:
          c.assertion = assertion_rule.detect(window.text, c.span)
          c.subject_scope = subject_rule.assign(window.text, section_heading)
      rule_result.add_window(window.window_id, candidates)
  return rule_result
```

### 2.9 `extraction/llm_fallback.py`

复用现有 `ExtractSkill.call()`，只传入规则未覆盖的窗口：

```
接口：
  LLMFallbackExtractor.extract(
      pending_windows: list[DocumentWindow],
      skill: ExtractSkill,
  ) -> list[FactCandidate]
```

规则完整覆盖的窗口不进入 LLM。

### 2.10 `ChainRunner` 接入规则引擎

**文件**：`backend/src/pipeline/skills/extraction/runner.py`，在 `_extract()` 前插入：

```python
# 步骤 1：确定性规则抽取
rule_result = self._rule_extractor.extract(source.text, windows)

# 步骤 2：LLM 补充（仅残留窗口）
llm_candidates = self._llm_fallback.extract(rule_result.pending_windows, self._extract_skill)

# 步骤 3：合并 → candidate_to_fact()（已有逻辑）
all_candidates = list(rule_result.candidates) + llm_candidates
```

**验收**：
- `uv run pytest backend/tests/core/source_fact_chain/` 全部通过
- 新增 `backend/tests/core/tools/fact_chain/test_rule_extractor.py`，验证 ABCC8、EIF2AK4、c.4306C>T、48 anos、5 meses 均被规则命中

---

## M3：扩展临床事实字段与事件链

### 3.1 扩展 `FIELD_MODES`

**文件**：`backend/src/core/shared/tools/fact_chain/contracts.py`

新增 `FIELD_MODES_V2`（继承旧 6 字段，向后兼容）：

| 字段 ID | 类型 | 主要来源 |
|---|---|---|
| B.age_at_presentation | Demographic | 正则 |
| B.symptom_duration | Temporal | 正则 |
| B.clinical_symptoms | Phenotype | 词典 |
| B.clinical_signs | Phenotype | 词典 |
| B.imaging_findings | Imaging | 词典 + 规则 |
| B.laboratory_results | Laboratory | 数值 + 词典 |
| B.functional_test_results | Test | 数值 + 规则 |
| B.hemodynamic_findings | Test | 词典 + 规则 |
| B.diagnosis | Diagnosis | 规则 + LLM 补充 |
| B.treatment | Treatment | 药物词典 |
| B.treatment_response | Outcome | 规则 + LLM 补充 |
| B.followup | Follow-up | 时间 + 规则 |
| B.outcome | Outcome | 规则 + LLM 补充 |
| A.zygosity | Genetics | 正则 |
| A.variant_consequence | Genetics | HGVS |
| A.acmg_classification | Genetics | 表格解析 |
| A.acmg_criteria | Genetics | 表格解析 |

`ChainConfig` 新增 `field_registry_version: Literal["v1", "v2"] = "v1"`。v1 模式下验证器只允许旧 6 个字段，v2 模式使用 `FIELD_MODES_V2`。

### 3.2 `events/event_builder.py`

```python
class ClinicalEventType(str, Enum):
    ADMISSION = "ADMISSION"
    DIAGNOSTIC_TEST = "DIAGNOSTIC_TEST"
    DIAGNOSIS = "DIAGNOSIS"
    TREATMENT_STARTED = "TREATMENT_STARTED"
    TREATMENT_STOPPED = "TREATMENT_STOPPED"
    DISCHARGE = "DISCHARGE"
    READMISSION = "READMISSION"
    CLINICAL_WORSENING = "CLINICAL_WORSENING"
    CLINICAL_IMPROVEMENT = "CLINICAL_IMPROVEMENT"
    FOLLOWUP = "FOLLOWUP"
    TRANSPLANT_REFERRAL = "TRANSPLANT_REFERRAL"

@dataclass(frozen=True)
class TimeExpression:
    type: Literal["absolute", "relative", "duration"]
    value: str           # ISO 8601 或 P2W 等 duration
    anchor_event_id: str | None = None

@dataclass(frozen=True)
class ClinicalEvent:
    event_id: str
    event_type: ClinicalEventType
    subject_id: str
    fact_ids: tuple[str, ...]
    time: TimeExpression | None
    description: str = ""
```

### 3.3 `events/timeline_builder.py`

```python
class TemporalRelation(str, Enum):
    BEFORE = "BEFORE"
    AFTER = "AFTER"
    DURING = "DURING"
    CAUSED = "CAUSED"
    WORSENED_AFTER = "WORSENED_AFTER"
    IMPROVED_AFTER = "IMPROVED_AFTER"

@dataclass(frozen=True)
class EventRelation:
    source_event_id: str
    target_event_id: str
    relation: TemporalRelation
```

时间解析优先级：葡萄牙语 Regex（`rules/temporal.py`）→ ISO 8601；相对表达式（"duas semanas depois"）→ `P2W` + `anchor_event_id`。HeidelTime 留作 M5 可选升级。

### 3.4 数据库：`clinical_events` 表

**迁移**：`database/migrations/0013_add_clinical_events.sql`

```sql
CREATE TABLE lingua_seeker.clinical_events (
    event_id        TEXT PRIMARY KEY,
    document_id     TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    subject_id      TEXT,
    fact_ids        TEXT[] NOT NULL DEFAULT '{}',
    time_type       TEXT,
    time_value      TEXT,
    anchor_event_id TEXT,
    description     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE lingua_seeker.event_relations (
    relation_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_event_id TEXT NOT NULL REFERENCES lingua_seeker.clinical_events(event_id),
    target_event_id TEXT NOT NULL REFERENCES lingua_seeker.clinical_events(event_id),
    relation_type   TEXT NOT NULL
);
```

**验收**：`backend/tests/core/tools/fact_chain/test_event_builder.py` 验证本文患者 7 个事件节点均能构建，且 DLCO 53% 和 42% 挂载到不同事件。

---

## M4：标准化升级 — Local-first 层

### 4.1 本地术语资源加载

**新目录**：`backend/src/core/tools/fact_chain/ontology/`

| 文件 | 数据来源 |
|---|---|
| `hgnc_loader.py` | `database/seeds/hgnc_complete_set.tsv` |
| `hpo_loader.py` | `database/seeds/hp.obo`（OBO 格式） |
| `mondo_loader.py` | `database/seeds/mondo.json`（JSON 格式） |
| `ucum_lookup.py` | 静态常量，无需文件 |

每个 loader 统一接口：

```python
def load(path: str) -> OntologyIndex
def lookup_exact(text: str) -> list[OntologyHit]
def lookup_alias(text: str) -> list[OntologyHit]

@dataclass(frozen=True)
class OntologyHit:
    ontology_id: str    # HP:0001234 / MONDO:0012345 / HGNC:1234
    label: str
    match_type: Literal["exact", "alias", "previous_symbol"]
    source: str
```

注意：HPO 无完整葡萄牙语官方翻译，保留现有 API Aggregator 处理多语言映射。RxNorm 偏美国市场，葡萄牙文献药物优先保留 INN 通用名。

### 4.2 `local_matcher.py`

**新建**：`backend/src/core/tools/standardization/local_matcher.py`

实现 `EntityMatcher` 协议，在现有三层（precise → similarity → MCP）**之前**插入 Local Exact Match：

```
gene      → hgnc_index.lookup_exact(text)
phenotype → hpo_index.lookup_exact(text) 或 lookup_alias(text)
disease   → mondo_index.lookup_exact(text)
variant   → 已有 precise_match（NM accession 格式正则）

命中 → MatchStatus.STANDARDIZED（MatchMethod.PRECISE，标注 source_db）
未命中 → 传递给下游 precise_match（现有逻辑）
```

### 4.3 `terminology_cache` 表

**迁移**：`database/migrations/0014_add_terminology_cache.sql`

```sql
CREATE TABLE lingua_seeker.terminology_cache (
    cache_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_text     TEXT NOT NULL,
    language        TEXT NOT NULL DEFAULT 'pt',
    entity_type     TEXT NOT NULL,
    ontology_id     TEXT,
    canonical_label TEXT,
    mapping_method  TEXT NOT NULL,
    mapping_status  TEXT NOT NULL,
    unmapped_reason TEXT,
    ontology_version TEXT,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_text, language, entity_type)
);
```

**Repository**：`backend/src/dao/postgresql/standardization/repositories/cache.py`

### 4.4 Unmapped 分类

**修改**：`backend/src/core/tools/standardization/core.py`

`EntityMatch.status == MatchStatus.UNMAPPED` 时追加 `unmapped_reason` 分类：

```python
def _classify_unmapped_reason(candidate, text: str) -> str:
    if _is_abbreviation(text): return "abbreviation"
    if _is_nonstandard_spelling(text): return "nonstandard_term"
    if _language_is_portuguese(text): return "language_gap"
    if _entity_type_unsupported(candidate.entity_type): return "unsupported_entity_type"
    return "ontology_gap"
```

**验收**：
- `uv run pytest backend/tests/core/tools/standardization/` 全部通过
- 新增 `test_local_matcher.py`，验证 ABCC8 → HGNC:76 本地命中，不触发 API

---

## M5：质量评估与 Review 闭环

### 5.1 `conflict_detector.py`

**新建**：`backend/src/core/tools/fact_chain/validation/conflict_detector.py`

```python
class ConflictType(str, Enum):
    SAME_FIELD_DIFFERENT_VALUE = "same_field_different_value"
    SECTION_CONTRADICTION = "section_contradiction"
    TABLE_TEXT_MISMATCH = "table_text_mismatch"
    TEMPORAL_ORDER_CONFLICT = "temporal_order_conflict"
    CERTAINTY_CONFLICT = "certainty_conflict"

class ConflictDetector:
    def detect(self, facts: list[SourceFact], events: list[ClinicalEvent]) -> list[SourceConflict]:
        conflicts = []
        conflicts += self._same_field_conflicts(facts)
        conflicts += self._temporal_conflicts(events)
        return conflicts
```

测试案例（来自本文）：
- 肺移植 vs 肝移植文字冲突 → `SAME_FIELD_DIFFERENT_VALUE`
- Figure 1 A/B 图注与正文不一致 → `TABLE_TEXT_MISMATCH`

### 5.2 `source_conflicts` 数据库表

**迁移**：`database/migrations/0015_add_source_conflicts.sql`

```sql
CREATE TABLE lingua_seeker.source_conflicts (
    conflict_id     TEXT PRIMARY KEY,
    document_id     TEXT NOT NULL,
    conflict_type   TEXT NOT NULL,
    claims          JSONB NOT NULL DEFAULT '[]',
    status          TEXT NOT NULL DEFAULT 'unresolved',
    resolved_by     TEXT,
    resolved_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 5.3 评估指标接口

**新建**：`backend/src/core/tools/fact_chain/evaluation/metrics.py`

| 指标 | 衡量内容 |
|---|---|
| evidence_exact_match | quote 完全匹配率 |
| mention_span_accuracy | value_span 精度 |
| field_accuracy | field_id 分类正确率 |
| subject_linking_accuracy | subject_scope 正确率 |
| negation_accuracy | polarity 准确率 |
| temporal_accuracy | 事件时序准确率 |
| normalization_accuracy | 本体映射正确率 |
| conflict_detection_recall | 矛盾检测召回率 |
| llm_calls_per_document | 每篇平均 LLM 调用次数 |
| processing_latency_seconds | 端到端耗时 |

注：`laboratory`、`followup` 应独立建立金标，不与其他字段混算召回率。

### 5.4 进度追踪

`pipeline_version` 字段贯穿所有新表（`document_blocks`、`clinical_events`、`source_conflicts`），格式 `"{major}.{minor}.{patch}"`，从 `src/core/config.py` 的 `Settings.pipeline_version` 读取。

---

## 文件变动汇总

### 新增文件

```
M1
  database/migrations/0012_add_document_blocks.sql
  backend/src/dao/postgresql/parsing/repositories/blocks.py

M2
  backend/src/core/tools/fact_chain/__init__.py
  backend/src/core/tools/fact_chain/contracts.py
  backend/src/core/tools/fact_chain/rules/__init__.py
  backend/src/core/tools/fact_chain/rules/gene.py
  backend/src/core/tools/fact_chain/rules/hgvs.py
  backend/src/core/tools/fact_chain/rules/numeric.py
  backend/src/core/tools/fact_chain/rules/medication.py
  backend/src/core/tools/fact_chain/rules/assertion.py
  backend/src/core/tools/fact_chain/rules/subject.py
  backend/src/core/tools/fact_chain/rules/temporal.py
  backend/src/core/tools/fact_chain/extraction/__init__.py
  backend/src/core/tools/fact_chain/extraction/rule_extractor.py
  backend/src/core/tools/fact_chain/extraction/llm_fallback.py
  backend/src/core/tools/fact_chain/validation/__init__.py
  backend/src/core/tools/fact_chain/validation/schema_validator.py
  backend/src/core/tools/fact_chain/validation/evidence_validator.py
  backend/src/core/tools/fact_chain/validation/value_validator.py

M3
  backend/src/core/tools/fact_chain/events/__init__.py
  backend/src/core/tools/fact_chain/events/event_builder.py
  backend/src/core/tools/fact_chain/events/timeline_builder.py
  database/migrations/0013_add_clinical_events.sql

M4
  backend/src/core/tools/fact_chain/ontology/__init__.py
  backend/src/core/tools/fact_chain/ontology/hgnc_loader.py
  backend/src/core/tools/fact_chain/ontology/hpo_loader.py
  backend/src/core/tools/fact_chain/ontology/mondo_loader.py
  backend/src/core/tools/fact_chain/ontology/ucum_lookup.py
  backend/src/core/tools/standardization/local_matcher.py
  backend/src/dao/postgresql/standardization/repositories/cache.py
  database/migrations/0014_add_terminology_cache.sql

M5
  backend/src/core/tools/fact_chain/validation/conflict_detector.py
  backend/src/core/tools/fact_chain/evaluation/__init__.py
  backend/src/core/tools/fact_chain/evaluation/metrics.py
  database/migrations/0015_add_source_conflicts.sql
```

### 修改现有文件

```
backend/src/core/shared/tools/fact_chain/contracts.py
  → SourceFact: +value_span_start, +value_span_end, +offset_unit
  → Subject: +scope: SubjectScope
  → 新增 SubjectScope 枚举
  → 新增 FIELD_MODES_V2（扩展 17 个字段）
  → ChainConfig: +field_registry_version

backend/src/core/shared/tools/fact_chain/core.py
  → candidate_to_fact(): 追加 value_span 计算逻辑

backend/src/pipeline/skills/extraction/runner.py
  → _extract(): 插入 RuleExtractor 调用，残留窗口传 LLM

backend/src/core/tools/standardization/core.py
  → 标准化流程前置 LocalMatcher
  → 增加 unmapped_reason 分类

backend/src/dao/postgresql/models.py
  → 追加 DocumentBlock SQLAlchemy model
```

---

## 执行约束

1. **新增依赖**：`uv add hgvs`；本体种子文件通过 `scripts/download_ontologies.sh` 拉取，不入 Git LFS。

2. **不破坏现有契约**：`SourceFact` 新字段全部默认 `None`；`FIELD_MODES` 保持不变；`ChainConfig.allowed_field_ids` 在 v1 模式下仍只允许旧 6 个字段。

3. **LLM 调用不会增加**：`llm_fallback.py` 只收缩 LLM 覆盖范围，不引入新调用路径。全文翻译（HY-MT3-7B）默认不启动。

4. **Review 服务边界不变**：`src/pipeline/skills/review/` 目录只读。新数据通过 `/api/v1/` 版本前缀向 Review 服务暴露。

5. **进度记录**：每个里程碑完成后写入 `progress.txt`；调试迭代记录到 `lesson.md`。

---

## 实施记录（2026-12-12）

### 已落地

| 里程碑 | 交付 | 验证 |
|---|---|---|
| M1 | `SourceFact.value_span_start/value_span_end/offset_unit`；`SubjectScope` + `Subject.scope`；`document_blocks` ORM/仓储/`save_blocks()`；Phase 2 经 `PostgresDocumentBlockStore` 落库 | `tests/core/source_fact_chain`、`tests/dao/postgresql/parsing`；真实 PostgreSQL round-trip |
| M2 | `src/core/tools/fact_chain/`（7 条规则、规则聚合器、LLM 残留合并、三类校验）；`ChainRunner` 规则前置 | `tests/core/tools/fact_chain`，ABCC8/EIF2AK4/c.4306C>T/48 anos/5 meses 全部规则命中且通过事实契约 |
| M3 | `FIELD_MODES_V2`（23 字段）+ `field_registry_version`；`EventBuilder`/`TimelineBuilder`；`clinical_events`/`event_relations`；Phase 3 产出 `events.jsonl`/`event_relations.jsonl` 并经 `PostgresFactChainWriter` 落库 + `GET /api/v1/fact-chain/{id}/timeline` | 示例病例 7 事件节点，DLCO 53% 与 42% 分挂不同事件；真实库 timeline 替换幂等 |
| M4 | 本体索引（HGNC/HPO/MONDO/UCUM）+ `LocalOntologyMatcher` + `terminology_cache`（每 run 写入）+ unmapped 五类归因 | ABCC8 本地命中不发下游调用；真实种子加载；缓存 upsert 幂等 |
| M5 | `ConflictDetector`（五类）+ `source_conflicts`（Phase 3 落库）+ `evaluation/metrics.py`（十项）+ `Settings.pipeline_version`；Phase 3 产出 `conflicts.jsonl` + `GET /api/v1/fact-chain/{id}/conflicts` | 肺移植 vs 肝移植、表格 vs 正文、反向日期均被检出；真实库 resolve 往返 |

### 与计划的偏差（均为环境/仓库约束导致，已在代码注释与本记录中标注）

1. **迁移文件**：计划写 `database/migrations/0012_add_document_blocks.sql` 等裸 SQL；
   实际按仓库约定交付 Alembic revision
   （`document_blocks_20261212 → clinical_events_20261212 → terminology_cache_20261212 → source_conflicts_20261212`，父修订 `variant_index_20261201`）。
2. **`clinical_events.fact_ids`**：计划为 `TEXT[]`，实现为 `JSONB` 列表——访问方式相同，且可在 SQLite 单元测试库上建表。
3. **`uv add hgvs`**：本环境不可安装（`hgvs` → `psycopg2` 无编译工具链）。改为内置离线 HGVS 语法校验，`hgvs` 库仅作安装时的二次校验。
4. **HGNC 标识符**：未下载 `hgnc_complete_set.tsv` 时使用 bootstrap 符号表且 `hgnc_id=None`；下载后自动改为官方 ID（`scripts/download_ontologies.sh`）。真实文件已验证：`ABCC8 → HGNC:59`，计划里写的 `HGNC:76` 与官方数据不符，以官方为准。
5. **`TABLE_TEXT_MISMATCH`**：不依赖 `document_blocks` 关联，按“引用内容是否为表格标记（`|` / `<table>`）”判定。

### 真实数据验证（临时目录，验后已删除）

| 本体 | 条目 | 别名 | 备注 |
|---|---|---|---|
| HGNC `hgnc_complete_set.txt` | 45,632 | 57,851 | `ABCC8 → HGNC:59` |
| HPO `hp.obo` | 20,605 | 27,876 | `Hypotonia`、`Low muscle tone`、`HP:0011398` 均解析到 `HP:0001252` |
| MONDO `mondo.json` | 31,830 | 90,600 | 真实发布使用 OBO IRI，加载器已按 IRI→CURIE 归一 |

### 历史事实无损验证（直接读 `data/pipeline` 下已落盘产物）

```
15 个 chain_run.json / 843 条已落盘 SourceFact
  → 全部可用新契约反序列化，fact_id 保持原值
  → 新字段 value_span_* 为 None、offset_unit 默认 unicode_codepoint、subject.scope=unknown（旧数据应有的默认值）
  → 用 derive_fact_id() 按新代码重算 843 条 identity：0 条不匹配
```

### 配置开关（可环境变量注入，默认保持旧行为）

| 键 | 默认 | 作用 |
|---|---|---|
| `fact_chain_field_registry` (`FACT_CHAIN_FIELD_REGISTRY`) | `v1` | `v1` 六字段 / `v2` 二十三字段；切换会使已持久化 chain run 因 config 指纹变化而重建 |
| `fact_chain_rule_short_circuit` (`FACT_CHAIN_RULE_SHORT_CIRCUIT`) | `false` | 规则覆盖的窗口是否跳过模型；关闭时不改变既有行为 |
| `pipeline_version` (`PIPELINE_VERSION`) | `1.0.0` | 写入 `document_blocks` / `clinical_events` / `source_conflicts` 的来源版本 |

### 暂存文件落位演练

合并 30 个现有 + 4 个暂存 Alembic revision 后静态解析：34 个 revision、唯一 head
`source_conflicts_20261212`、无悬空父修订；`scripts/download_ontologies.sh` 通过 `bash -n`。

### PostgreSQL 迁移验证（临时库，验后已删除）

```
upgrade head                              → alembic_version = source_conflicts_20261212
information_schema 列比对                  → 5 张新表列全集与 ORM 完全一致（missing=[] extra=[]）
仓储 round-trip                            → document_blocks 幂等、timeline 替换幂等、冲突 resolve、缓存 upsert/未映射过滤、read store 映射
第二轮（含 Phase 3 writer）                 → writer 两次写入同一 doc 幂等；read store 读出 2 个 DIAGNOSTIC_TEST 事件（2021-03/2021-09）+ 1 条 BEFORE 关系
downgrade variant_index_20261201           → 新表全部删除，version 回退
upgrade head (再次) / DROP DATABASE        → 通过 / 探针库已清理
```

### 待办（不在本次代码范围内）

- 将种子放入 `database/seeds/`（执行 `scripts/download_ontologies.sh`；当前离线环境已验证加载器可用）。
- 在**生产库**上执行 `upgrade head`（探针库已验证迁移与仓储可用；生产库本次未触碰）。
- 金标集建立后接入 `evaluation/metrics.py`（`laboratory`、`followup` 独立金标，不与其他字段混算召回）。
