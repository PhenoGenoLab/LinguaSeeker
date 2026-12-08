# ACMG Evidence Normalization Fixes Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Status:** completed
**Created:** 2026-06-09
**Completed:** 2026-06-09
**PR:** merged (fd8229a3)

**Goal:** Fix critical ACMG evidence extraction errors around HGVS fields, semantic age/evidence interpretation, duplicate facts, enum/value normalization, and HPO-ready phenotype mapping.

**Architecture:** Keep the existing Orchestrated Vertical Slice Architecture. Phase 2 stays responsible for extracting and validating typed evidence items; Phase 3 stays responsible for entity resolution and normalized IDs. Add small deterministic post-processing components inside existing feature slices instead of rewriting the pipeline or embedding business rules in the orchestrator.

**Tech Stack:** Python 3.12, Pydantic, pytest, Ruff, existing LangGraph workflow, existing Phase 2 extraction contracts, existing Phase 3 standardization contracts.

---

## Scope and Success Criteria

This plan addresses five review findings:

1. Coordinates such as `chr6_44270253` must not be accepted as HGVS genomic variants, reference sequences, or legacy names.
2. Variant-critical fields must require true HGVS-like molecular content where applicable, not prose-only splice descriptions.
3. Age of onset, computational prediction, functional evidence, prediction-tool names, de novo status, consanguinity, obligate carriers, and similar values must be normalized deterministically after LLM extraction.
4. Repeated facts across chunks/tracks must be merged into one canonical item per `(group_id, field_id, normalized_value)` with confidence/source preservation.
5. Phenotype text must be projected toward HPO IDs when Phase 3 has a terminology match, while preserving unmapped text for review.

Non-goals:

- Do not implement a full ACMG scoring engine.
- Do not call external annotation APIs for allele frequencies or HGVS conversion.
- Do not guess missing nucleotide changes from coordinates alone.
- Do not replace existing LLM prompts with a new extraction architecture.

Before implementation, search `.old_version/` for reusable parsing or graph-sync logic:

```bash
cd backend
rg -n "hgvs|variant_hgvs|phenotype|HPO|de novo|consanguinity|obligate|prediction|in silico|age_of_onset" .old_version/src .old_version/tests
```

Expected: reusable ideas may exist in `.old_version/src/domain/graph/sync.py`, but code must be adapted to current contracts and must not introduce stable bare-dict returns.

---

### Task 1: Add Typed Normalization Contracts

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/contracts.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_contracts.py`

**Step 1: Write the failing test**

Add to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_contracts.py`:

```python
[已省略 49 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.contracts import (
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_contracts.py::test_evidence_normalization_issue_contract -v
```

Expected: FAIL with import error for the new contract classes.

**Step 3: Add minimal contracts**

Add to `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/contracts.py`:

```python
class EvidenceNormalizationIssueType(str, Enum):
    INVALID_HGVS = "invalid_hgvs"
    MISSING_VARIANT_DETAIL = "missing_variant_detail"
    SEMANTIC_CONFLICT = "semantic_conflict"
    GENERIC_PREDICTION_TOOL = "generic_prediction_tool"
    VALUE_NORMALIZED = "value_normalized"
    DUPLICATE_MERGED = "duplicate_merged"


class EvidenceNormalizationSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class EvidenceNormalizationIssue(BaseModel):
    issue_type: EvidenceNormalizationIssueType
    severity: EvidenceNormalizationSeverity = EvidenceNormalizationSeverity.WARNING
    field_id: str
    message: str
    original_value: str | int | float | bool | list[str] | None = None
    normalized_value: str | int | float | bool | list[str] | None = None
```

Add `normalization_issues: list[EvidenceNormalizationIssue] = Field(default_factory=list)` to both contracts:

- `EvidenceExtractionResult`
- `EvidenceExtractionState`

Do not add it to only one of the two; the workflow writes to state and the service copies state into the result.

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_contracts.py::test_evidence_normalization_issue_contract -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/contracts.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_contracts.py
git commit -m "feat: add evidence normalization issue contracts"
```

---

### Task 2: Reject Coordinate-Only Values in HGVS and Reference Fields

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/core.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py`

**Step 1: Write the failing tests**

Create `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py`:

```python
[已省略 86 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for ACMG-oriented evidence value normalization."""
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py -v
```

Expected: FAIL because `normalization.py` does not exist.

**Step 3: Implement minimal normalizer**

Create `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`:

```python
[已省略 85 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Deterministic ACMG evidence value normalization."""
```

**Step 4: Wire normalizer into the existing workflow**

In `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/core.py`, keep `FieldValueNormalizer` for catalog enum rules but delegate ACMG-specific validation to `AcmgEvidenceValueNormalizer` later in Task 7. Do not wire yet if that would break existing tests; Task 7 wires the graph once all normalizers are complete.

**Step 5: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py
git commit -m "fix: reject coordinate-only HGVS evidence values"
```

---

### Task 3: Normalize Core ACMG Field Values

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py`

**Step 1: Add failing tests**

Append:

```python
[已省略 44 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_de_novo_status_is_normalized_to_enum_value() -> None:
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py -v
```

Expected: FAIL on the new normalization expectations.

**Step 3: Implement field mappings**

Add private methods to `AcmgEvidenceValueNormalizer`:

```python
[已省略 63 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _normalize_one(self, item: EvidenceItem) -> tuple[EvidenceItem, list[EvidenceNormalizationIssue]]:
```

Use `object` internally only as parameter type; do not use bare dict return values.

**Step 4: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py
git commit -m "fix: normalize ACMG segregation field values"
```

---

### Task 4: Guard Age of Onset Against Milestone Misclassification

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py`

**Step 1: Add failing value-normalization test**

Append:

```python
def test_age_of_onset_rejects_developmental_milestone_text() -> None:
    item = _item("B.age_of_onset", "started sitting with support at the age of 15 months")

    items, issues = AcmgEvidenceValueNormalizer().normalize([item])

    assert items[0].status == EvidenceStatus.NOT_FOUND
    assert items[0].value is None
    assert issues[0].issue_type.value == "semantic_conflict"


def test_age_of_onset_does_not_reject_non_milestone_support_text() -> None:
    item = _item("B.age_of_onset", "required respiratory support from age 2")

    items, issues = AcmgEvidenceValueNormalizer().normalize([item])

    assert items[0].status == EvidenceStatus.FOUND
    assert items[0].value == "required respiratory support from age 2"
    assert issues == []
```

**Step 2: Add failing prompt test**

Add to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py`:

```python
from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.catalog import EVIDENCE_FIELD_SPECS
from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.contracts import Track
from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.prompts import get_catalog_extraction_prompt


def test_catalog_prompt_distinguishes_age_of_onset_from_milestones() -> None:
    prompt = get_catalog_extraction_prompt(
        document_id="doc",
        track=Track.ORIGINAL,
        text="started sitting with support at the age of 15 months; referred at 17 months",
        catalog=EVIDENCE_FIELD_SPECS,
        evidence_map_summary="AARS2 case",
    )

    assert "Do NOT use developmental milestones as B.age_of_onset" in prompt
    assert "referral, diagnosis, first symptoms, or presentation age" in prompt
```

**Step 3: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py::test_age_of_onset_rejects_developmental_milestone_text \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py::test_catalog_prompt_distinguishes_age_of_onset_from_milestones \
  -v
```

Expected: FAIL.

**Step 4: Implement deterministic guard**

In `AcmgEvidenceValueNormalizer._normalize_one`, add:

```python
        if item.field_id == "B.age_of_onset":
            return self._normalize_age_of_onset(item)
```

Add:

```python
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _normalize_age_of_onset(self, item: EvidenceItem) -> tuple[EvidenceItem, list[EvidenceNormalizationIssue]]:
```

**Step 5: Update prompt**

In `get_catalog_extraction_prompt`, add a new rule after the disease diagnosis rules:

```text
20. For B.age_of_onset, extract referral, diagnosis, first symptoms, or presentation age. Do NOT use developmental milestones as B.age_of_onset, for example sitting, walking, or speaking ages unless the sentence explicitly states symptom onset.
```

**Step 6: Run tests**

Run:

```bash
cd backend
uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py::test_age_of_onset_rejects_developmental_milestone_text \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py::test_catalog_prompt_distinguishes_age_of_onset_from_milestones \
  -v
```

Expected: PASS.

**Step 7: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py
git commit -m "fix: prevent milestone ages from onset extraction"
```

---

### Task 5: Separate Computational Prediction From Functional Evidence

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py`

**Step 1: Add failing tests**

Append:

```python
[已省略 42 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_in_silico_functional_phrase_is_not_functional_evidence() -> None:
```

Add to `test_prompts.py`:

```python
def test_catalog_prompt_requires_named_prediction_tools() -> None:
    prompt = get_catalog_extraction_prompt(
        document_id="doc",
        track=Track.ORIGINAL,
        text="functional analysis by in silico tools",
        catalog=EVIDENCE_FIELD_SPECS,
        evidence_map_summary="AARS2 case",
    )

    assert "Computational predictions support PP3/BP4 only" in prompt
    assert "Do not treat in silico predictions as F.functional_result" in prompt
    assert "E.prediction_tools_list requires named tools" in prompt
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py::test_catalog_prompt_requires_named_prediction_tools \
  -v
```

Expected: FAIL.

**Step 3: Implement deterministic guards**

In `AcmgEvidenceValueNormalizer._normalize_one`, add:

```python
        if item.field_id.startswith("F."):
            return self._reject_in_silico_functional(item)
        if item.field_id == "E.prediction_tools_list":
            return self._normalize_prediction_tools(item)
```

Add:

```python
[已省略 55 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _reject_in_silico_functional(self, item: EvidenceItem) -> tuple[EvidenceItem, list[EvidenceNormalizationIssue]]:
```

**Step 4: Update prompt rules**

Add:

```text
21. Computational predictions support PP3/BP4 only. Do not treat in silico predictions as F.functional_result, F.assay_type, or other functional evidence fields unless there is a real wet-lab, cell, animal, or patient-derived assay.
22. E.prediction_tools_list requires named tools such as SpliceAI, CADD, REVEL, PolyPhen-2, SIFT, MutationTaster, or MaxEntScan. Generic phrases like "in silico tools" are insufficient and must be not_found.
```

**Step 5: Run tests**

Run:

```bash
cd backend
uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py::test_catalog_prompt_requires_named_prediction_tools \
  -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/prompts.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_prompts.py
git commit -m "fix: separate computational and functional evidence"
```

---

### Task 6: Merge Duplicate Evidence Items by Normalized Fact Key

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py`

**Step 1: Add failing test**

Append:

```python
[已省略 63 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_duplicate_facts_merge_by_group_field_and_value() -> None:
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py::test_duplicate_facts_merge_by_group_field_and_value -v
```

Expected: FAIL because duplicates are preserved.

**Step 3: Implement merge after per-item normalization**

In `AcmgEvidenceValueNormalizer.normalize`, normalize each item first, then merge:

```python
        merged, merge_issues = self._merge_duplicates(normalized)
        issues.extend(merge_issues)
        return merged, issues
```

Add:

```python
[已省略 69 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _merge_duplicates(self, items: list[EvidenceItem]) -> tuple[list[EvidenceItem], list[EvidenceNormalizationIssue]]:
```

If Ruff flags `dict[...]` return annotations, this code is okay because no function returns a bare dict. It only uses a local mapping.

**Step 4: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py
git commit -m "fix: merge duplicate extracted evidence facts"
```

---

### Task 7: Wire Normalization Into Phase 2 Workflow

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/api.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py`

**Step 1: Add failing workflow test**

Add to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py`:

```python
[已省略 40 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.cross_lingual_process_and_extract_evidence.extract_evidence.contracts import (
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py::test_workflow_normalization_node_rejects_coordinate_only_hgvs -v
```

Expected: FAIL because `_node_value_normalization` does not exist.

**Step 3: Add normalization node**

In `workflow.py`, import:

```python
from .normalization import AcmgEvidenceValueNormalizer
```

In `__init__`, add:

```python
        self._value_normalizer = AcmgEvidenceValueNormalizer()
```

Add:

```python
    def _node_value_normalization(self, state: EvidenceExtractionState) -> EvidenceExtractionState:
        value_normalizer = getattr(self, "_value_normalizer", AcmgEvidenceValueNormalizer())
        items, issues = value_normalizer.normalize(state.evidence_items)
        state.evidence_items = items
        state.normalization_issues = [*state.normalization_issues, *issues]
        return state
```

Wire graph edges by replacing the existing direct `group_assignment -> source_grounding` edge. Do not leave both paths in place.

```python
graph.add_node("value_normalization", self._node_value_normalization)
graph.add_edge("catalog_extraction", "special_evidence")
graph.add_edge("special_evidence", "group_assignment")
graph.add_edge("group_assignment", "value_normalization")
graph.add_edge("value_normalization", "source_grounding")
```

Apply the same node and edge replacement to `_build_async_graph`: add `value_normalization`, add `group_assignment -> value_normalization`, add `value_normalization -> source_grounding`, and remove the old `group_assignment -> source_grounding` edge in both sync and async graph builders.

**Step 4: Propagate issues through service result**

In `api.py`, when returning `EvidenceExtractionResult`, include:

```python
normalization_issues=state.normalization_issues,
```

**Step 5: Run workflow tests**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_async.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/workflow.py backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/api.py backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py
git commit -m "feat: add ACMG evidence normalization stage"
```

---

### Task 8: Add ACMG-Ready Projection Contracts in Phase 3

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/contracts.py`
- Test: `backend/tests/core/standardize_entities_and_align_knowledge/test_contracts.py`

**Step 1: Write failing tests**

Add:

```python
from src.core.standardize_entities_and_align_knowledge.contracts import (
    AcmgReadyEvidenceItem,
    AcmgReadyEvidenceSet,
)


def test_acmg_ready_contracts_capture_hpo_ids_and_normalized_values() -> None:
    item = AcmgReadyEvidenceItem(
        field_id="B.clinical_phenotypes",
        normalized_key="clinical_phenotypes",
        normalized_value=["HP:0001263", "HP:0001252"],
        raw_values=("global developmental delay", "hypotonia"),
        source_field_ids=("B.clinical_phenotypes",),
    )
    evidence_set = AcmgReadyEvidenceSet(document_id="doc-1", items=(item,))

    assert evidence_set.items[0].normalized_value == ["HP:0001263", "HP:0001252"]
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_contracts.py::test_acmg_ready_contracts_capture_hpo_ids_and_normalized_values -v
```

Expected: FAIL with import error.

**Step 3: Add dataclass contracts**

Add to `contracts.py`:

```python
@dataclass(frozen=True)
class AcmgReadyEvidenceItem:
    """Normalized evidence fact suitable for rules-based ACMG consumers."""

    field_id: str
    normalized_key: str
    normalized_value: str | int | float | bool | list[str] | None
    raw_values: tuple[str, ...] = ()
    source_field_ids: tuple[str, ...] = ()
    confidence: float = 0.0


@dataclass(frozen=True)
class AcmgReadyEvidenceSet:
    """Document-level normalized evidence projection for ACMG scoring consumers."""

    document_id: str
    items: tuple[AcmgReadyEvidenceItem, ...] = ()
```

Add `acmg_ready: AcmgReadyEvidenceSet | None = None` to `StandardizationResult`.

**Step 4: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_contracts.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/contracts.py backend/tests/core/standardize_entities_and_align_knowledge/test_contracts.py
git commit -m "feat: add ACMG-ready evidence projection contracts"
```

---

### Task 9: Project Phenotypes to HPO IDs When Standardized

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/acmg_projection.py`
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/core.py`
- Test: `backend/tests/core/standardize_entities_and_align_knowledge/test_acmg_projection.py`
- Test: `backend/tests/core/standardize_entities_and_align_knowledge/test_core.py`

**Step 1: Write failing projection test**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_acmg_projection.py`:

```python
[已省略 58 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for ACMG-ready normalized evidence projection."""
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_acmg_projection.py -v
```

Expected: FAIL because `acmg_projection.py` does not exist.

**Step 3: Implement projector**

Create `backend/src/core/standardize_entities_and_align_knowledge/acmg_projection.py`:

```python
[已省略 73 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Project standardized entities into ACMG-ready evidence facts."""
```

**Step 4: Wire into StandardizationService**

In `core.py`, import `AcmgReadyProjector`, instantiate in `__init__`, and include projection in `StandardizationResult`:

```python
from src.core.standardize_entities_and_align_knowledge.acmg_projection import AcmgReadyProjector

class StandardizationService:
    def __init__(self, matcher: TerminologyMatcher, repository: StandardizationRepository):
        self._matcher = matcher
        self._repository = repository
        self._acmg_projector = AcmgReadyProjector()
```

Before return:

```python
        acmg_ready = self._acmg_projector.project(input_data, matches)
```

Return:

```python
            acmg_ready=acmg_ready,
```

**Step 5: Add service test**

Append to `backend/tests/core/standardize_entities_and_align_knowledge/test_core.py`:

```python
[已省略 33 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

**Step 6: Run tests**

Run:

```bash
cd backend
uv run pytest \
  tests/core/standardize_entities_and_align_knowledge/test_acmg_projection.py \
  tests/core/standardize_entities_and_align_knowledge/test_core.py \
  -v
```

Expected: PASS.

**Step 7: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/acmg_projection.py backend/src/core/standardize_entities_and_align_knowledge/core.py backend/tests/core/standardize_entities_and_align_knowledge/test_acmg_projection.py backend/tests/core/standardize_entities_and_align_knowledge/test_core.py
git commit -m "feat: project standardized evidence to ACMG-ready facts"
```

---

### Task 10: Add Regression Fixture for the AARS2 Review Case

**Files:**
- Create: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_aars2_regression.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`

**Step 1: Write focused regression test**

Create:

```python
[已省略 58 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Regression tests for AARS2 extraction review findings."""
```

**Step 2: Run test**

Run:

```bash
cd backend
uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_aars2_regression.py -v
```

Expected: PASS if prior tasks are complete; otherwise fix only the minimal normalizer logic needed.

**Step 3: Commit**

```bash
git add backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_aars2_regression.py backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py
git commit -m "test: add AARS2 evidence normalization regression coverage"
```

---

### Task 11: Update Developer Documentation

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/README.md`
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/README.md`
- Modify: `progress.txt`

**Step 1: Update Phase 2 README**

In `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/README.md`, add a short section:

```markdown
## ACMG Value Normalization

`normalization.py` runs after group assignment and before source grounding. It rejects coordinate-only HGVS/reference values, normalizes segregation and family values, blocks developmental milestone ages from `B.age_of_onset`, keeps computational prediction evidence out of functional evidence fields, and merges duplicate facts by `(group_id, field_id, normalized_value)`.

Normalization emits `EvidenceNormalizationIssue` records so UI and review workflows can show exactly which extracted values were rejected or rewritten.
```

**Step 2: Update Phase 3 README**

In `backend/src/core/standardize_entities_and_align_knowledge/README.md`, add:

```markdown
## ACMG-Ready Projection

`acmg_projection.py` converts standardized entity matches into compact rules-engine facts. Phenotype matches with `HP:` identifiers are exposed as `hpo_terms`, while unmapped phenotype text remains available in the original evidence items for human review.
```

**Step 3: Record project progress**

Append to root `progress.txt`:

```text
[2026-06-09] ACMG evidence normalization and HPO projection fixes planned [completed]
```

**Step 4: Run doc-related checks**

Run:

```bash
cd backend
uv run ruff check src/core/cross_lingual_process_and_extract_evidence/extract_evidence src/core/standardize_entities_and_align_knowledge tests/core/cross_lingual_process_and_extract_evidence/extract_evidence tests/core/standardize_entities_and_align_knowledge
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/README.md backend/src/core/standardize_entities_and_align_knowledge/README.md progress.txt
git commit -m "docs: document ACMG evidence normalization flow"
```

---

### Task 12: Final Verification and Review Package

**Files:**
- Modify: `lesson.md` only if debugging or failed iterations occurred during execution

**Step 1: Run focused backend tests**

Run:

```bash
cd backend
uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_value_normalization.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_aars2_regression.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_workflow_async.py \
  tests/core/standardize_entities_and_align_knowledge/test_acmg_projection.py \
  tests/core/standardize_entities_and_align_knowledge/test_core.py \
  -v
```

Expected: PASS.

**Step 2: Run wider module tests**

Run:

```bash
cd backend
uv run pytest \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence \
  tests/core/standardize_entities_and_align_knowledge \
  -v
```

Expected: PASS.

**Step 3: Run lint**

Run:

```bash
cd backend
uv run ruff check src/core/cross_lingual_process_and_extract_evidence/extract_evidence src/core/standardize_entities_and_align_knowledge tests/core/cross_lingual_process_and_extract_evidence/extract_evidence tests/core/standardize_entities_and_align_knowledge
```

Expected: PASS.

**Step 4: Request code review**

Use @requesting-code-review before merge. Review focus:

- No coordinate-only values survive in HGVS/reference fields.
- Prompt rules and deterministic normalization agree.
- No stable function return type uses bare `dict`.
- Duplicate merge does not collapse distinct variant groups.
- HPO projection only emits standardized `HP:` IDs and preserves raw text.

**Step 5: Final commit if documentation/lesson updates remain**

```bash
git status --short
git add lesson.md progress.txt
git commit -m "docs: record ACMG normalization verification notes"
```

Only run this commit if those files changed during implementation.
