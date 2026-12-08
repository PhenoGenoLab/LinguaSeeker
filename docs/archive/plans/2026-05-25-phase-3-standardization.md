# Phase 3 Entity Standardization Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build the Phase 3 MVP that imports local biomedical terminology resources, standardizes Phase 2 evidence entities, and persists standardized evidence bindings into the existing PostgreSQL evidence schema.

**Architecture:** Keep Phase 3 as an orchestrated vertical slice under `backend/src/core/standardize_entities_and_align_knowledge/`. A `DualResultAdapter` converts current Phase 2 dual-track extraction output into typed standardization input; deterministic matchers use unified terminology reference tables; a repository writes normalized entities, run evidence, bindings, and current-best canonical evidence. Migrations create reference tables, while import scripts stream local terminology files into those tables.

**Tech Stack:** Python 3.12, Pydantic, SQLAlchemy 2.0 async ORM, Alembic, PostgreSQL JSONB, loguru, pytest, uv, Ruff

---

**Status:** completed
**Created:** 2026-05-25
**Completed:** 2026-05-25
**PR:** pending

## Prerequisites

- Read `docs/plans/2026-05-25-phase-3-standardization-design.md`.
- Use @test-driven-development for each implementation task.
- Use @systematic-debugging for any unexpected test failure.
- Use @verification-before-completion before claiming completion.
- Use @module-guide after the module is implemented and tests pass.
- Use @doc-organize after docs are updated.
- Do not commit unrelated dirty worktree changes.

## Confirmed Decisions

- MVP input is `DualEvidenceExtractionResult`; `FusedResultAdapter` is a future extension.
- The caller passes `source_document_id` and `processing_run_id`.
- Reference data uses `terminology_entries`, `terminology_aliases`, and `terminology_relationships`.
- Entries are only `gene`, `disease`, `phenotype`, and `variant`.
- ClinGen MONDO disease IDs create source-limited disease entries.
- ClinVar imports from `variant_summary.txt`, excludes 0-star/evidence-free rows, and imports 1-star and above rows.
- Matchers are deterministic: exact and synonym only, no edit-distance fuzzy, no vectors, no Agent disambiguation.
- `normalized_entities.standardization_status` includes `ambiguous`.
- Binding roles are fixed: gene=`subject`, variant=`target`, disease/phenotype=`context`.
- `entity_scope_hash` is chain-level.
- `run_evidence_items` stores FOUND and non-FOUND items.
- `canonical_evidence_items` stores FOUND plus review-relevant problem statuses; ordinary NOT_FOUND remains run-level only.
- Canonical priority is `FOUND > SOURCE_INVALID > OCR_GAP > TABLE_UNGROUNDED > NOT_FOUND`, then confidence.

---

### Task 1: Add Terminology ORM Models

**Files:**
- Modify: `backend/src/dao/models.py`
- Modify: `backend/tests/dao/test_models.py`

**Step 1: Write the failing tests**

Append tests that assert the ORM metadata contains the terminology tables and key constraints:

```python
def test_terminology_reference_tables_exist() -> None:
    metadata = Base.metadata
    assert "terminology_entries" in metadata.tables
    assert "terminology_aliases" in metadata.tables
    assert "terminology_relationships" in metadata.tables


def test_terminology_entries_unique_source_external_id() -> None:
    table = _table("terminology_entries")
    assert ("source_db", "external_id") in _unique_constraint_columns(table)


def test_terminology_aliases_lookup_index_exists() -> None:
    table = _table("terminology_aliases")
    index = _index_by_name(table, "ix_terminology_aliases_lookup")
    assert tuple(expression.name for expression in index.expressions) == (
        "entity_type",
        "normalized_alias",
    )


def test_terminology_relationship_object_is_nullable() -> None:
    table = _table("terminology_relationships")
    assert table.c.object_entry_id.nullable is True
```

If `_index_by_name` is missing in `test_models.py`, add:

```python
def _index_by_name(table, name: str):
    for index in table.indexes:
        if index.name == name:
            return index
    raise AssertionError(f"Missing index {name}")
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/dao/test_models.py -v
```

Expected: FAIL because the terminology models do not exist.

**Step 3: Implement the minimal ORM models**

Add to `backend/src/dao/models.py`:

```python
[已省略 69 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class TerminologyEntry(Base, TimestampMixin):
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/dao/test_models.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/dao/models.py backend/tests/dao/test_models.py
git commit -m "feat(standardization): add terminology reference models"
```

---

### Task 2: Add Alembic Migration for Terminology Tables

**Files:**
- Create: `database/migrations/versions/2026-05-25_add_terminology_reference_tables.py`
- Modify: `backend/tests/dao/test_alembic_migration.py`

**Step 1: Write the failing migration tests**

Add tests that load the new revision and capture terminology table columns:

```python
[已省略 29 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _load_terminology_revision_module():
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/dao/test_alembic_migration.py::test_terminology_migration_relationship_object_nullable -v
```

Expected: FAIL because the revision file does not exist.

**Step 3: Create the migration**

Create a revision with:

```python
[已省略 90 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""add terminology reference tables
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/dao/test_alembic_migration.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add database/migrations/versions/2026-05-25_add_terminology_reference_tables.py backend/tests/dao/test_alembic_migration.py
git commit -m "feat(standardization): add terminology reference migration"
```

---

### Task 3: Add Phase 3 Contracts and Normalizers

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/__init__.py`
- Create: `backend/src/core/standardize_entities_and_align_knowledge/contracts.py`
- Create: `backend/src/core/standardize_entities_and_align_knowledge/normalizers.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/__init__.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_contracts.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_normalizers.py`

**Step 1: Write the failing contract tests**

Create `test_contracts.py`:

```python
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from src.core.standardize_entities_and_align_knowledge.contracts import (
```

Create `test_normalizers.py`:

```python
from src.core.standardize_entities_and_align_knowledge.normalizers import (
    make_entity_scope_hash,
    normalize_lookup_text,
)


def test_lookup_normalization_is_stable() -> None:
    assert normalize_lookup_text("  Charcot-Marie Tooth  ") == "charcot-marie tooth"


def test_entity_scope_hash_is_order_independent() -> None:
    left = make_entity_scope_hash([
        ("target", "ClinVarVariation:123"),
        ("subject", "HGNC:1100"),
    ])
    right = make_entity_scope_hash([
        ("subject", "HGNC:1100"),
        ("target", "ClinVarVariation:123"),
    ])

    assert left == right
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_contracts.py tests/core/standardize_entities_and_align_knowledge/test_normalizers.py -v
```

Expected: FAIL because the package does not exist.

**Step 3: Implement the contracts and normalizers**

Add to `contracts.py`:

```python
[已省略 79 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from __future__ import annotations
```

Add to `normalizers.py`:

```python
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from __future__ import annotations
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_contracts.py tests/core/standardize_entities_and_align_knowledge/test_normalizers.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge backend/tests/core/standardize_entities_and_align_knowledge
git commit -m "feat(standardization): add typed phase three contracts"
```

---

### Task 4: Implement Terminology Import Parsers

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/importers.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_importers.py`

**Step 1: Write the failing parser tests**

Create small in-memory fixture tests:

```python
[已省略 29 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from pathlib import Path
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py -v
```

Expected: FAIL because `importers.py` does not exist.

**Step 3: Implement minimal parser contracts and HGNC/ClinVar review filtering**

Add parser dataclasses:

```python
[已省略 38 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@dataclass(frozen=True)
```

Implement:

```python
ZERO_STAR_REVIEW_STATUSES = {
    "",
    "-",
    "no assertion criteria provided",
    "no classification provided",
    "no classification for the single variant",
    "no classifications from unflagged records",
}


def is_importable_clinvar_review_status(review_status: str) -> bool:
    return normalize_lookup_text(review_status) not in ZERO_STAR_REVIEW_STATUSES
```

Implement `parse_hgnc_rows()` with `csv.DictReader(delimiter="\t")`, split aliases on comma, and emit primary/alias/previous symbol aliases.

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/importers.py backend/tests/core/standardize_entities_and_align_knowledge/test_importers.py
git commit -m "feat(standardization): parse terminology import rows"
```

---

### Task 5: Complete Terminology Import Coverage and CLI

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/importers.py`
- Create: `scripts/import_terminology.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_importers.py`

**Step 1: Write failing tests for OMIM, HPO, ClinGen, and ClinVar**

Add fixture tests that verify:

- OMIM disease rows create `OMIM:<id>` disease entries.
- HPO rows create `HP:<id>` phenotype entries.
- ClinGen MONDO rows create `MONDO:<id>` source-limited disease entries and `gene_associated_with_disease` relationships.
- ClinVar rows create `ClinVarVariation:<VariationID>` variant entries, `rs<RS#>` aliases, and `variant_has_clinical_significance` relationships with `object_external_id is None`.

Example ClinVar assertion:

```python
def test_parse_clinvar_rows_keeps_significance_as_scalar_relationship(tmp_path: Path) -> None:
    path = tmp_path / "variant_summary.txt"
    path.write_text(
        "#AlleleID\tType\tName\tGeneID\tGeneSymbol\tHGNC_ID\tClinicalSignificance\tClinSigSimple\tLastEvaluated\tRS# (dbSNP)\t"
        "nsv/esv (dbVar)\tRCVaccession\tPhenotypeIDS\tPhenotypeList\tOrigin\tOriginSimple\tAssembly\tChromosomeAccession\t"
        "Chromosome\tStart\tStop\tReferenceAllele\tAlternateAllele\tCytogenetic\tReviewStatus\tNumberSubmitters\tGuidelines\t"
        "TestedInGTR\tOtherIDs\tSubmitterCategories\tVariationID\n"
        "1\tsingle nucleotide variant\tNM_000059.4(BRCA2):c.5946del\t675\tBRCA2\tHGNC:1101\tPathogenic\t1\t2024-01-01\t80359550\t"
        "-\tRCV0001\tOMIM:612555\tBreast cancer\tgermline\tgermline\tGRCh38\tNC_000013.11\t13\t1\t1\tA\t-\t-\t"
        "criteria provided, single submitter\t1\t-\tN\t-\t-\t12345\n",
        encoding="utf-8",
    )

    batch = parse_clinvar_rows(path, version="clinvar_test")

    assert batch.entries[0].external_id == "ClinVarVariation:12345"
    assert any(alias.alias_text == "rs80359550" for alias in batch.aliases)
    relationship = batch.relationships[0]
    assert relationship.relationship_type == "variant_has_clinical_significance"
    assert relationship.object_external_id is None
    assert relationship.raw_payload["clinical_significance"] == "Pathogenic"
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py -v
```

Expected: FAIL for missing parser functions.

**Step 3: Implement the remaining parsers and CLI**

Implement streaming parser functions:

- `parse_omim_rows(root: Path, version: str) -> ImportBatch`
- `parse_hpo_rows(root: Path, version: str) -> ImportBatch`
- `parse_clingen_rows(root: Path, version: str) -> ImportBatch`
- `parse_clinvar_rows(path: Path, version: str) -> ImportBatch`

Create `scripts/import_terminology.py`:

```python
[已省略 32 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Import local terminology database files into PostgreSQL reference tables."""
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/importers.py scripts/import_terminology.py backend/tests/core/standardize_entities_and_align_knowledge/test_importers.py
git commit -m "feat(standardization): import local terminology sources"
```

---

### Task 6: Implement Terminology and Evidence Repository

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/repositories.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_repositories.py`

**Step 1: Write failing repository tests with a fake async session**

Test that repository methods execute expected table inserts/selects without requiring PostgreSQL:

```python
[已省略 29 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class FakeSession:
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_repositories.py -v
```

Expected: FAIL because `repositories.py` does not exist.

**Step 3: Implement repository skeleton**

Add methods:

- `find_alias_candidates(entity_type: EntityType, raw_text: str) -> tuple[TerminologyCandidate, ...]`
- `upsert_terminology_batch(batch: ImportBatch) -> None`
- `upsert_normalized_entity(match: EntityMatch) -> str`
- `insert_run_evidence_items(input_data: StandardizationInput, matches: tuple[EntityMatch, ...]) -> tuple[str, ...]`
- `insert_entity_bindings(...) -> None`
- `upsert_canonical_evidence(...) -> None`

Use SQLAlchemy statements against `TerminologyEntry`, `TerminologyAlias`, `TerminologyRelationship`, `NormalizedEntity`, `RunEvidenceItem`, `EvidenceEntityBinding`, and `CanonicalEvidenceItem`.

Repository methods returning flexible SQL row payloads may use `# noqa: dict-return` only with a short reason.

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_repositories.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/repositories.py backend/tests/core/standardize_entities_and_align_knowledge/test_repositories.py
git commit -m "feat(standardization): add persistence repository"
```

---

### Task 7: Implement Deterministic Matchers

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/matchers.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py`

**Step 1: Write failing matcher tests**

Use a fake repository:

```python
[已省略 53 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class FakeRepository:
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py -v
```

Expected: FAIL because `matchers.py` does not exist.

**Step 3: Implement matcher rules**

Implement:

```python
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class TerminologyMatcher:
```

Ranking rules:

- gene: keep HGNC only.
- disease: OMIM choices first; HPO/MONDO fallback only when no OMIM candidate exists.
- phenotype: keep HPO only.
- variant: keep ClinVar only.

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/matchers.py backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py
git commit -m "feat(standardization): match entities deterministically"
```

---

### Task 8: Implement Dual Result Adapter

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/adapters.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_adapters.py`

**Step 1: Write failing adapter tests**

Create a minimal `DualEvidenceExtractionResult` and verify candidates:

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_dual_result_adapter_extracts_chain_candidates() -> None:
```

Add a second test for phenotype extraction from `B.hpo_terms` and `B.clinical_phenotypes`.

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_adapters.py -v
```

Expected: FAIL because `adapters.py` does not exist.

**Step 3: Implement `DualResultAdapter`**

Implement:

- Iterate original then translated results.
- Prefer EvidenceChain for gene/disease/variant candidates.
- Extract phenotype candidates from phenotype-bearing field IDs.
- Deduplicate by `(entity_type, raw_text, chain_id)` after normalization.
- Preserve raw original/translated track payloads in `StandardizationInput.track_payloads`.

Use fixed role mapping:

```python
ROLE_BY_ENTITY_TYPE = {
    EntityType.GENE: BindingRole.SUBJECT,
    EntityType.VARIANT: BindingRole.TARGET,
    EntityType.DISEASE: BindingRole.CONTEXT,
    EntityType.PHENOTYPE: BindingRole.CONTEXT,
}
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_adapters.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/adapters.py backend/tests/core/standardize_entities_and_align_knowledge/test_adapters.py
git commit -m "feat(standardization): adapt dual extraction results"
```

---

### Task 9: Implement Standardization Service

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/core.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_core.py`

**Step 1: Write failing service tests**

Use fake matcher and repository:

```python
[已省略 57 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class FakeMatcher:
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_core.py -v
```

Expected: FAIL because `core.py` does not exist.

**Step 3: Implement service and result contract**

Add `StandardizationResult` to `contracts.py`:

```python
@dataclass(frozen=True)
class StandardizationResult:
    document_id: str
    match_count: int
    standardized_count: int
    ambiguous_count: int
    unmapped_count: int
    normalized_entity_ids: tuple[str, ...]
```

Implement `StandardizationService.run()`:

```python
class StandardizationService:
    def __init__(self, matcher: TerminologyMatcher, repository: StandardizationRepository):
        self._matcher = matcher
        self._repository = repository

    async def run(self, input_data: StandardizationInput) -> StandardizationResult:
        matches = tuple([await self._matcher.match(candidate) for candidate in input_data.candidates])
        entity_ids = tuple([await self._repository.upsert_normalized_entity(match) for match in matches])
        await self._repository.persist_run_evidence(input_data, matches)
        await self._repository.persist_bindings(input_data, matches, entity_ids)
        await self._repository.upsert_canonical_evidence(input_data, matches, entity_ids)
        return StandardizationResult(
            document_id=input_data.document_id,
            match_count=len(matches),
            standardized_count=sum(match.status == MatchStatus.STANDARDIZED for match in matches),
            ambiguous_count=sum(match.status == MatchStatus.AMBIGUOUS for match in matches),
            unmapped_count=sum(match.status == MatchStatus.UNMAPPED for match in matches),
            normalized_entity_ids=entity_ids,
        )
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_core.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/core.py backend/src/core/standardize_entities_and_align_knowledge/contracts.py backend/tests/core/standardize_entities_and_align_knowledge/test_core.py
git commit -m "feat(standardization): orchestrate entity matching"
```

---

### Task 10: Add Public API Facade

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/api.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_api.py`

**Step 1: Write failing facade tests**

```python
def test_api_exposes_standardization_service_class() -> None:
    from src.core.standardize_entities_and_align_knowledge.api import EntityStandardizationService

    assert EntityStandardizationService is not None
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_api.py -v
```

Expected: FAIL because `api.py` does not exist.

**Step 3: Implement facade**

Implement `EntityStandardizationService`:

```python
class EntityStandardizationService:
    def __init__(self, cfg: Any, session: Any):
        self._cfg = cfg
        self._session = session

    async def run_dual_result(
        self,
        result: DualEvidenceExtractionResult,
        *,
        source_document_id: str,
        processing_run_id: str,
    ) -> StandardizationResult:
        repository = StandardizationRepository(self._session)
        matcher = TerminologyMatcher(repository)
        adapter = DualResultAdapter()
        input_data = adapter.to_standardization_input(
            result,
            source_document_id=source_document_id,
            processing_run_id=processing_run_id,
        )
        return await StandardizationService(matcher, repository).run(input_data)
```

Implement `import_terminology()` for `scripts/import_terminology.py` to call importer parsers and repository upserts.

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_api.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/api.py backend/tests/core/standardize_entities_and_align_knowledge/test_api.py
git commit -m "feat(standardization): expose phase three facade"
```

---

### Task 11: Add Integration Test for Dual Result Standardization

**Files:**
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_integration.py`

**Step 1: Write failing integration test**

Use fake repository-backed terminology candidates and run:

```python
async def test_dual_result_standardization_pipeline_standardizes_gene_variant_disease() -> None:
    result = build_minimal_dual_result(
        gene="BRCA1",
        disease="Breast cancer",
        variant="rs80359550",
        phenotype="Breast carcinoma",
    )

    service = build_service_with_fake_repository()
    output = await service.run_dual_result(
        result,
        source_document_id="source-1",
        processing_run_id="run-1",
    )

    assert output.standardized_count >= 3
    assert output.ambiguous_count == 0
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_integration.py -v
```

Expected: FAIL until all facade wiring is complete.

**Step 3: Fix wiring only**

Fix imports, constructor wiring, missing typed fields, and fake repository test helpers. Do not broaden feature scope.

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_integration.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/tests/core/standardize_entities_and_align_knowledge/test_integration.py backend/src/core/standardize_entities_and_align_knowledge
git commit -m "test(standardization): cover dual result pipeline"
```

---

### Task 12: Verify Type Safety, Ruff, and Targeted Tests

**Files:**
- Modify only files needed to fix verification failures.

**Step 1: Run targeted tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge tests/dao/test_models.py tests/dao/test_alembic_migration.py -v
```

Expected: PASS.

**Step 2: Run Ruff**

Run:

```bash
cd backend
uv run ruff check src/core/standardize_entities_and_align_knowledge src/dao tests/core/standardize_entities_and_align_knowledge tests/dao
```

Expected: PASS.

**Step 3: Fix only Phase 3 regressions**

If tests or Ruff fail, use @systematic-debugging:

- Read the failing assertion.
- Reproduce with the narrowest command.
- Fix only the relevant file.
- Re-run the failing command.

**Step 4: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge backend/tests/core/standardize_entities_and_align_knowledge backend/src/dao backend/tests/dao database/migrations scripts/import_terminology.py
git commit -m "fix(standardization): satisfy phase three verification"
```

Skip this commit if there are no changes after verification.

---

### Task 13: Add Module Guide and Update Project Progress

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/README.md`
- Modify: `docs/README.md`
- Modify: `progress.txt`

**Step 1: Generate the module guide**

Use @module-guide for:

```text
backend/src/core/standardize_entities_and_align_knowledge/
```

The guide must cover:

- public facade usage
- contracts
- import flow
- matcher rules
- repository write boundaries
- unsupported next-iteration features

**Step 2: Update progress**

Append:

```text
[2026-05-25] Phase 3 entity standardization MVP implemented with terminology reference tables, deterministic matching, and evidence persistence [completed]
```

**Step 3: Organize docs**

Use @doc-organize to keep `docs/README.md` current.

**Step 4: Run final verification**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge tests/dao/test_models.py tests/dao/test_alembic_migration.py -v
uv run ruff check src/core/standardize_entities_and_align_knowledge src/dao tests/core/standardize_entities_and_align_knowledge tests/dao
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/README.md docs/README.md progress.txt
git commit -m "docs(standardization): document phase three module"
```

---

## Execution Notes

- Keep `database/terminology_database/` untracked unless the project explicitly decides to version local terminology files.
- Do not import the 28G dbSNP file in this plan.
- Do not add model configuration for embedding or reasoning in this plan.
- Do not mutate existing Phase 2 extraction contracts unless a failing Phase 3 adapter test proves a contract gap.
- Do not use bare `dict` return annotations in backend code. Use dataclasses, Pydantic models, or `TypedDict`; add `# noqa: dict-return` only for intentionally unstructured SQL projection rows.
