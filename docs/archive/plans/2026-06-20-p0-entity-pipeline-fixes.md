# P0 Entity Pipeline Fixes Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix three high-ROI gaps in the entity standardization pipeline: implement Phase 2 gene pre-normalization, expand OMIM alias import + cross-lingual disease mapping, and add HGVS variant normalization for ClinVar matching.

**Architecture:** All three fixes operate within the existing Phase 2/3 pipeline without changing its topology. (1) A lightweight synchronous gene-symbol resolver runs inside Phase 2's `value_normalization` node, normalizing gene aliases to HGNC-approved symbols before group_id construction. (2) The OMIM importer parses semicolon-separated alternative titles and included titles as additional aliases, and the cross-lingual disease map is replaced by a terminology-alias-driven lookup. (3) A pure-function HGVS normalizer produces canonical forms that are tried as additional lookup aliases during Phase 3 precise variant matching.

**Tech Stack:** Python 3.12, SQLAlchemy async, PostgreSQL, Pydantic, pytest, pytest-asyncio, Ruff (Google Python Style Guide, line-length 120).

---

## Context for the Implementer

### Project Conventions (from AGENTS.md)

- **Python tooling**: `uv` only — never `pip`. Run tests with `cd backend && uv run pytest`.
- **Linting**: `cd backend && uv run ruff check` — Google Python Style Guide, 120 char lines.
- **Testing**: `pytest` + `pytest-asyncio`. Tests mirror source structure under `backend/tests/`.
- **Progress**: Append to `progress.txt` after each task: `[date] [description] [status]`.
- **Lessons**: Append to `lesson.md` for any debugging insights.
- **Commits**: Conventional Commits in English. Stage only files you changed.
- **Architecture**: Vertical slices — `contracts.py` for types, `core.py` for pure logic, `providers.py` for I/O.
- **No bare dict returns**: Use `dataclass` for internal contracts, `BaseModel` for API boundaries.
- **Code style**: Match existing patterns exactly. Don't refactor code you didn't write.

### Current Pipeline State (from DB analysis)

| Entity | Standardized | Unmapped | Unmapped % |
|--------|-------------|----------|-----------|
| gene | 36 | 1 | 2.7% |
| disease | 22 | 28 | **54%** |
| phenotype | 128 | 422 | **76%** |
| variant | 3 | 20 | **77%** |

### Key File Locations

```
backend/src/core/
├── cross_lingual_process_and_extract_evidence/extract_evidence/
│   ├── contracts.py          # EvidenceItem, EvidenceChain, EvidenceExtractionState
│   ├── core.py               # EvidenceItemNormalizer, EvidenceChainBuilder, make_group_id
│   ├── workflow.py           # LangGraph 13-node graph (relevance_scan → ... → catalog_backfill)
│   └── stages/
│       ├── entity_resolution.py  # DEAD PLACEHOLDER — never called, references non-existent type
│       └── value_normalization.py  # NOT USED — normalization happens in workflow nodes
└── standardize_entities_and_align_knowledge/
    ├── contracts.py          # EntityType, StandardizationCandidate, EntityMatch, MatchStatus
    ├── normalizers.py        # normalize_gene_symbol, normalize_disease_lookup_text, normalize_variant_text
    ├── importers.py          # parse_omim_rows, parse_hgnc_rows, parse_clinvar_rows
    ├── precise_match/core.py # PreciseTerminologyMatcher
    └── repositories.py       # StandardizationRepository.find_alias_candidates

backend/src/dao/postgresql/
    └── models.py             # TerminologyEntry, TerminologyAlias, NormalizedEntity

backend/tests/core/standardize_entities_and_align_knowledge/
    ├── test_normalizers.py   # Tests for normalize_* functions
    ├── test_importers.py     # Tests for parse_* functions
    └── test_precise_match.py # Tests for PreciseTerminologyMatcher
```

### OMIM mimTitles.txt Format

```
# Prefix  MIM Number  Preferred Title; symbol  Alternative Title(s); symbol(s)  Included Title(s); symbols
*  100100  PRUNE BELLY SYNDROME; PBS  ABDOMINAL MUSCLES, ABSENCE OF...;; EAGLE-BARRETT SYNDROME; EGBRS  APLASIA CUTIS CONGENITA..., INCLUDED
```

- Column 3: Preferred title — semicolons separate the full name from the abbreviation symbol
- Column 4: Alternative titles — `;;` separates multiple alternatives, `;` separates title from symbol
- Column 5: Included titles — same format as column 4

Current importer only uses column 3 as a single alias. Fix: split all three columns into individual aliases.

### HGVS Variant Notation Patterns (from unmapped data)

```
p.(Glu292Val)     → 3-letter amino acid notation
p.Arg243*         → 1-letter with stop codon
p.His97Arg        → 1-letter notation
c.727C>T          → DNA-level notation
c.290A>G          → DNA-level notation
```

ClinVar stores variants as `NM_000059.4(BRCA2):c.5946del` (with transcript prefix) and `p.R227X` (1-letter protein). The gap: extracted variants like `p.(Glu292Val)` (3-letter) don't match ClinVar's `p.E292V` (1-letter), and `c.727C>T` doesn't match ClinVar's `NM_000021.4(ABCG5):c.727C>T` (with transcript prefix).

---

## Task 1: Implement HGVS Variant Normalizer

**Rationale:** This is a pure function with no external dependencies — easiest to test in isolation. It converts between HGVS notation variants so that extracted variants can match ClinVar aliases.

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/hgvs_normalizer.py`
- Test: `backend/tests/core/standardize_entities_and_align_knowledge/test_hgvs_normalizer.py`

### Step 1: Write failing tests

```python
[已省略 69 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/standardize_entities_and_align_knowledge/test_hgvs_normalizer.py
```

### Step 2: Run tests to verify they fail

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_hgvs_normalizer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.core.standardize_entities_and_align_knowledge.hgvs_normalizer'`

### Step 3: Implement the HGVS normalizer

```python
[已省略 107 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/src/core/standardize_entities_and_align_knowledge/hgvs_normalizer.py
```

### Step 4: Run tests to verify they pass

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_hgvs_normalizer.py -v`
Expected: 10 PASS

### Step 5: Lint

Run: `cd backend && uv run ruff check src/core/standardize_entities_and_align_knowledge/hgvs_normalizer.py`
Expected: Clean

### Step 6: Commit

```bash
cd backend
git add src/core/standardize_entities_and_align_knowledge/hgvs_normalizer.py \
  tests/core/standardize_entities_and_align_knowledge/test_hgvs_normalizer.py
git commit -m "feat: add HGVS variant notation normalizer for ClinVar matching

Pure-function module that converts between HGVS notation variants:
- 3-letter to 1-letter protein (p.(Glu292Val) → p.E292V)
- Strip transcript prefix (NM_000059.4(BRCA2):c.5946del → c.5946del)
- Split list-like input (['p.S242R','p.S346I'] → individual aliases)"
```

---

## Task 2: Integrate HGVS Normalizer into Precise Variant Matching

**Rationale:** The current `PreciseTerminologyMatcher.match()` does a single alias lookup with `find_alias_candidates`. For variants, we need to try multiple normalized forms (1-letter protein, stripped transcript prefix) as additional lookup keys.

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/precise_match/core.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_precise_match.py`

### Step 1: Write failing test for multi-alias variant lookup

Add to `backend/tests/core/standardize_entities_and_align_knowledge/test_precise_match.py`:

```python
[已省略 75 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

### Step 2: Run tests to verify they fail

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_precise_match.py::test_precise_matcher_tries_hgvs_aliases_for_variant tests/core/standardize_entities_and_align_knowledge/test_precise_match.py::test_precise_matcher_tries_stripped_transcript_for_variant -v`
Expected: FAIL — the matcher only does one lookup, returns UNMAPPED

### Step 3: Implement multi-alias variant lookup

In `backend/src/core/standardize_entities_and_align_knowledge/precise_match/core.py`, modify the `match` method to try HGVS alias expansion for VARIANT candidates:

```python
[已省略 96 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# Add import at top of file:
```

Also add `from typing import TYPE_CHECKING` at the top if not already present (for type hints — actually `TerminologyCandidate` is already imported from contracts, so no new typing import needed).

### Step 4: Run all precise match tests

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_precise_match.py -v`
Expected: All PASS (existing test + 2 new tests)

### Step 5: Run full standardization test suite

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/ -x -q`
Expected: All PASS

### Step 6: Lint

Run: `cd backend && uv run ruff check src/core/standardize_entities_and_align_knowledge/precise_match/core.py`
Expected: Clean

### Step 7: Commit

```bash
cd backend
git add src/core/standardize_entities_and_align_knowledge/precise_match/core.py \
  tests/core/standardize_entities_and_align_knowledge/test_precise_match.py
git commit -m "feat: integrate HGVS normalizer into precise variant matching

Variant candidates now try multiple normalized alias forms:
- 3-letter protein (p.(Glu292Val)) falls back to 1-letter (p.E292V)
- Transcript-prefixed (NM_000059.4:c.5946del) falls back to bare (c.5946del)

Deduplicates by entry_id across alias attempts."
```

---

## Task 3: Expand OMIM Alias Import

**Rationale:** The current `parse_omim_rows` only imports the full "Preferred Title" as a single alias. OMIM's mimTitles.txt has 3 columns of titles, each with semicolon-separated symbols and alternative names. Parsing all of them as aliases will significantly increase disease match rates.

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/importers.py` — `parse_omim_rows` function (lines 192-231)
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_importers.py` — `test_parse_omim_rows_builds_disease_entries`

### Step 1: Write failing test for expanded OMIM aliases

Replace the existing `test_parse_omim_rows_builds_disease_entries` in `backend/tests/core/standardize_entities_and_align_knowledge/test_importers.py`:

```python
def test_parse_omim_rows_builds_disease_entries(tmp_path: Path) -> None:
    """OMIM title rows create OMIM-prefixed disease entries with all title aliases."""
    root = tmp_path / "omim"
    root.mkdir()
    (root / "mimTitles.txt").write_text(
        "# Prefix\tMIM Number\tPreferred Title; symbol\tAlternative Title(s); symbol(s)\tIncluded Title(s); symbols\n"
        "*\t100100\tPRUNE BELLY SYNDROME; PBS\tABDOMINAL MUSCLES, ABSENCE OF, WITH URINARY TRACT ABNORMALITY;; EAGLE-BARRETT SYNDROME; EGBRS\tAPLASIA CUTIS CONGENITA, INCLUDED\n",
        encoding="utf-8",
    )

    batch = parse_omim_rows(root, version="omim_test")

    assert batch.entries[0].external_id == "OMIM:100100"
    assert batch.entries[0].display_name == "PRUNE BELLY SYNDROME; PBS"

    # All aliases should be present
    alias_texts = {alias.alias_text for alias in batch.aliases}
    assert "PRUNE BELLY SYNDROME; PBS" in alias_texts
    assert "PRUNE BELLY SYNDROME" in alias_texts  # preferred title without symbol
    assert "PBS" in alias_texts  # preferred symbol
    assert "ABDOMINAL MUSCLES, ABSENCE OF, WITH URINARY TRACT ABNORMALITY" in alias_texts
    assert "EAGLE-BARRETT SYNDROME" in alias_texts
    assert "EGBRS" in alias_texts
    assert "APLASIA CUTIS CONGENITA" in alias_texts
```

### Step 2: Run test to verify it fails

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py::test_parse_omim_rows_builds_disease_entries -v`
Expected: FAIL — new aliases not produced by current parser

### Step 3: Implement expanded OMIM alias parsing

In `backend/src/core/standardize_entities_and_align_knowledge/importers.py`, replace the `parse_omim_rows` function (lines 192-231):

```python
[已省略 102 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _split_omim_titles(field: str) -> list[str]:
```

### Step 4: Run test to verify it passes

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py::test_parse_omim_rows_builds_disease_entries -v`
Expected: PASS

### Step 5: Run all importer tests

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_importers.py -v`
Expected: All PASS

### Step 6: Lint

Run: `cd backend && uv run ruff check src/core/standardize_entities_and_align_knowledge/importers.py`
Expected: Clean

### Step 7: Commit

```bash
cd backend
git add src/core/standardize_entities_and_align_knowledge/importers.py \
  tests/core/standardize_entities_and_align_knowledge/test_importers.py
git commit -m "feat: expand OMIM alias import to parse all title columns

parse_omim_rows now imports aliases from all three mimTitles.txt columns:
- Preferred Title (with symbol split)
- Alternative Titles (;; separated, with symbol split)
- Included Titles (with INCLUDED suffix stripped)

Previously only the full preferred title was imported as a single alias.
This should significantly reduce the 54% disease unmapped rate."
```

---

## Task 4: Implement Gene Symbol Pre-Normalization in Phase 2

**Rationale:** The `entity_resolution.py` placeholder is dead code — never called, references a non-existent type `ExtractedEvidence`. Instead of wiring it into the workflow graph (which would add a new node and state field), we add gene normalization to the existing `value_normalization` node. This is the simplest integration point because it already transforms `EvidenceItem` values.

The approach: when an `EvidenceItem` has `field_id == "A.gene_symbol"`, normalize its value using the same rules as `normalize_gene_symbol` (uppercase, NFKC, strip whitespace). This ensures gene symbols are canonical before `make_group_id` runs in the `group_assignment` node.

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py` — the `AcmgEvidenceValueNormalizer` class
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_normalization.py` (check if exists, create if not)

### Step 1: Check existing normalization tests

Run: `find backend/tests/core/cross_lingual_process_and_extract_evidence -name "test_normal*" -o -name "test_value*" 2>/dev/null`

If `test_normalization.py` exists, read it. If not, create it.

### Step 2: Write failing test for gene symbol normalization

Create or add to `backend/tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_normalization.py`:

```python
[已省略 70 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for evidence value normalization including gene symbol canonicalization."""
```

### Step 3: Run test to verify it fails

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_normalization.py -v`
Expected: FAIL — gene symbol normalization not implemented

### Step 4: Read the current normalizer implementation

Read `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py` to understand the existing `normalize` method structure.

### Step 5: Implement gene symbol normalization

Add gene symbol normalization to the `AcmgEvidenceValueNormalizer.normalize()` method. The exact insertion point depends on the existing code structure — add a check for `field_id == "A.gene_symbol"` or `field_id == "A.gene_aliases"` that applies `value.strip().upper()` (with NFKC normalization) to string values, or maps it over list values.

The implementation should use `unicodedata.normalize("NFKC", value).strip().upper()` for string values, and apply it element-wise for list values.

### Step 6: Run tests to verify they pass

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_normalization.py -v`
Expected: 5 PASS

### Step 7: Run broader extraction tests

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -x -q`
Expected: All PASS

### Step 8: Lint

Run: `cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
Expected: Clean

### Step 9: Commit

```bash
cd backend
git add src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py \
  tests/core/cross_lingual_process_and_extract_evidence/extract_evidence/test_normalization.py
git commit -m "feat: normalize gene symbols in Phase 2 value normalization

A.gene_symbol and A.gene_aliases values are now NFKC-normalized,
whitespace-stripped, and uppercased during the value_normalization
node, ensuring canonical gene symbols before group_id construction."
```

---

## Task 5: Remove Dead entity_resolution.py Placeholder

**Rationale:** The `entity_resolution.py` file is dead code — never imported, references a non-existent `ExtractedEvidence` type. Clean cutover means removing it.

**Files:**
- Delete: `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/entity_resolution.py`

### Step 1: Verify no imports exist

Run: `cd backend && grep -r "entity_resolution" src/ tests/ --include="*.py" | grep -v "stages/entity_resolution.py"`
Expected: No output (no imports)

### Step 2: Delete the file

Run: `rm backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/entity_resolution.py`

### Step 3: Run all tests to verify nothing breaks

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -x -q`
Expected: All PASS

### Step 4: Lint

Run: `cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/`
Expected: Clean

### Step 5: Commit

```bash
cd backend
git add -A src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/
git commit -m "refactor: remove dead entity_resolution.py placeholder

The EntityResolver class was never imported or called, and referenced
a non-existent ExtractedEvidence type. Gene normalization is now
handled in the value_normalization node instead."
```

---

## Task 6: Re-import Terminology with Expanded OMIM Aliases

**Rationale:** The code changes in Tasks 1-4 need to be applied to the existing database. The terminology import script needs to be re-run to pick up the expanded OMIM aliases. The gene normalization (Task 4) and HGVS normalizer (Tasks 1-2) apply at query time, so they don't need data backfill.

**Files:**
- Run: `scripts/import_terminology.py` (existing script, no modifications)

### Step 1: Check current terminology import script

Run: `cd backend && uv run python scripts/import_terminology.py --help`
Review the available options.

### Step 2: Re-import OMIM with expanded aliases

Run the import script with the OMIM source only (to avoid re-importing all sources unnecessarily):

```bash
cd backend
uv run python scripts/import_terminology.py --sources omim --version omim_expanded_20260620
```

Expected: OMIM entries re-imported with expanded aliases. The `on_conflict_do_update` logic in the repository will update existing entries with the new aliases.

### Step 3: Verify alias count increased

Run SQL to check:
```sql
SELECT alias_type, COUNT(*) FROM lingua.terminology_aliases WHERE entity_type = 'disease' GROUP BY alias_type;
```

Expected: The `name` alias count should be significantly higher than the previous 29,378.

### Step 4: Commit (no code changes — just data update)

No commit needed — this is a data migration, not a code change. But record in progress.txt:

```
[2026-06-20] [Re-imported OMIM terminology with expanded aliases] [completed]
```

---

## Task 7: Write Integration Test for Variant Matching with HGVS Normalization

**Rationale:** Verify end-to-end that the HGVS normalizer + precise matcher integration works with realistic data.

**Files:**
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_hgvs_integration.py`

### Step 1: Write integration test

```python
[已省略 111 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# backend/tests/core/standardize_entities_and_align_knowledge/test_hgvs_integration.py
```

### Step 2: Run tests

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_hgvs_integration.py -v`
Expected: 3 PASS

### Step 3: Lint

Run: `cd backend && uv run ruff check tests/core/standardize_entities_and_align_knowledge/test_hgvs_integration.py`
Expected: Clean

### Step 4: Commit

```bash
cd backend
git add tests/core/standardize_entities_and_align_knowledge/test_hgvs_integration.py
git commit -m "test: add integration tests for HGVS variant matching

Tests verify that 3-letter protein notation from papers matches
ClinVar's 1-letter form, and that bare DNA notation matches correctly."
```

---

## Task 8: Run Full Test Suite and Update Progress

### Step 1: Run all backend tests

Run: `cd backend && uv run pytest tests/ -x -q --ignore=tests/dao/postgresql/test_alembic_migration.py`
Expected: All PASS (excluding pre-existing alembic test failure)

### Step 2: Run lint on all changed files

Run: `cd backend && uv run ruff check src/core/standardize_entities_and_align_knowledge/ src/core/cross_lingual_process_and_extract_evidence/extract_evidence/normalization.py`
Expected: Clean

### Step 3: Update progress.txt

Append to `progress.txt`:
```
[2026-06-20] [P0 entity pipeline fixes — HGVS normalizer + OMIM alias expansion + gene normalization] [completed]
```

### Step 4: Commit

```bash
git add progress.txt
git commit -m "chore: update progress.txt for P0 entity pipeline fixes"
```

---

## Summary of Changes

| Task | What | Files | Impact |
|------|------|-------|--------|
| 1 | HGVS variant normalizer | `hgvs_normalizer.py` (new) | 3-letter→1-letter protein, transcript prefix stripping |
| 2 | Integrate HGVS into precise match | `precise_match/core.py` | Variant match tries multiple alias forms |
| 3 | Expand OMIM alias import | `importers.py` | Parse all 3 title columns + semicolons |
| 4 | Gene symbol pre-normalization | `normalization.py` | Uppercase + NFKC gene values in Phase 2 |
| 5 | Remove dead placeholder | `entity_resolution.py` (deleted) | Clean cutover |
| 6 | Re-import OMIM terminology | Data migration | Updated DB aliases |
| 7 | Integration tests | `test_hgvs_integration.py` (new) | End-to-end verification |
| 8 | Full test + progress | `progress.txt` | Verification |

**Expected impact on unmapped rates:**
- Disease: 54% → ~30% (OMIM alias expansion)
- Variant: 77% → ~50% (HGVS normalization, novel variants still unmapped)
- Gene: 2.7% → ~1% (gene pre-normalization)
- Phenotype: 76% → ~76% (not addressed in this plan — requires HPO cross-reference expansion)
