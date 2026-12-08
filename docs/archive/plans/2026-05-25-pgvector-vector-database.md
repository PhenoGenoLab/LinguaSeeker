# pgvector Vector Database Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add pgvector vector database for Phase 3 entity standardization — semantic similarity search as optional fallback when deterministic terminology matching fails.

**Architecture:** `terminology_embeddings` table with `vector(1536)`, HNSW index. `VectorRepository` in DAO for similarity search. `EmbeddingProvider` calling model-server `POST /v1/embeddings` (port 8001). `VectorFallbackMatcher` in Phase 3 matchers as optional second-pass. Guarded by `config.pgvector_enabled`.

**Tech Stack:** pgvector 0.8+ (PG extension), pgvector 0.3+ (Python), SQLAlchemy 2.0, httpx, Alembic, pytest-asyncio.

**Config (already exists):** `PostgreSQLConfig.pgvector_enabled: bool = True`, `EmbeddingConfig(base_url, model, dimension=1536, batch_size=10)`.

---

## Phase A: Audit Existing Integration

### Task A1: Verify Phase 3 ↔ DAO ↔ Migration parity

**Files:**
- Read: `backend/src/dao/models.py` (all)
- Read: `database/migrations/versions/2026-05-25_add_terminology_reference_tables.py` (all)
- Read: `backend/src/core/standardize_entities_and_align_knowledge/repositories.py` (all)

**Step 1: Run DAO model tests**

Run: `cd backend && uv run pytest tests/dao/test_models.py -v -k "terminology"`
Expected: PASS (6 tests: table_exists, unique_source_external_id, lookup_index, relationship_object_nullable, entity_type_normalized_name_index, source_db_index).

**Step 2: Run repository tests**

Run: `cd backend && uv run pytest tests/core/standardize_entities_and_align_knowledge/test_repositories.py -v`
Expected: All PASS.

**Step 3: Verify migration chain**

Run: `cd backend && uv run alembic -c database/alembic.ini history`
Expected: `4a82b5793055` → `add_terminology_20260525` (head).

**Step 4: Manual verify** — models.py TerminologyEntry/TerminologyAlias/TerminologyRelationship columns match migration create_table columns.

**Step 5: No commit** (verification only — gaps unlikely per progress.txt lines 98-110).

---

## Phase B: pgvector Foundation

### Task B1: Add pgvector Python dependency + register type

**Files:**
- Modify: `backend/pyproject.toml`
- Modify: `backend/src/dao/connection.py`

**Step 1: Add pgvector to pyproject.toml**

Add `"pgvector>=0.3.0"` to `[project] dependencies` in `backend/pyproject.toml:34` (before `"socks>=0"`).

**Step 2: Install**

Run: `cd backend && uv pip install -e ".[dev]"`

**Step 3: Verify import**

Run: `cd backend && uv run python -c "from pgvector.sqlalchemy import Vector; print('OK')"`
Expected: prints OK.

**Step 4: Register Vector type in connection.py**

Add after line 9 in `backend/src/dao/connection.py` (after existing imports):

```python
# ── pgvector type registration ────────────────────────────────────────────
# Register the pgvector Vector type at module load so it's available
# for raw-SQL similarity operators (<->, <=>) in repository queries.
try:
    from pgvector.sqlalchemy import Vector  # noqa: F401
except ImportError:
    Vector = None  # type: ignore[assignment]
```

**Step 5: Commit**

```bash
git add backend/pyproject.toml backend/uv.lock backend/src/dao/connection.py
git commit -m "chore: add pgvector dependency and register Vector type"
```

---

### Task B2: Create pgvector extension + embedding table migration

**Files:**
- Create: `database/migrations/versions/2026-05-25_enable_pgvector_and_embeddings.py`
- Create: `backend/tests/dao/test_pgvector_migration.py`

**Step 1: Write the failing migration test**

Create `backend/tests/dao/test_pgvector_migration.py`:

```python
[已省略 64 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for pgvector migration."""
```

**Step 2: Run test — verify it FAILS**

```bash
cd backend
uv run pytest tests/dao/test_pgvector_migration.py -v
```
Expected: FAIL — migration file not found.

**Step 3: Create migration**

```bash
cd backend
uv run alembic -c database/alembic.ini revision -m "enable pgvector and embeddings"
```

Rename the generated file to `2026-05-25_enable_pgvector_and_embeddings.py`.
Fix `down_revision = "add_terminology_20260525"`.

Replace `upgrade()` / `downgrade()`:

```python
[已省略 65 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""enable pgvector and embeddings
```

**Step 4: Run test — verify it PASSES**

```bash
cd backend
uv run pytest tests/dao/test_pgvector_migration.py -v
```
Expected: PASS (4 tests).

**Step 5: Commit**

```bash
git add database/migrations/versions/2026-05-25_enable_pgvector_and_embeddings.py \
        backend/tests/dao/test_pgvector_migration.py
git commit -m "feat: add pgvector extension + terminology_embeddings migration"
```

---

### Task B3: Add TerminologyEmbedding model to DAO

**Files:**
- Modify: `backend/src/dao/models.py`
- Modify: `backend/tests/dao/test_models.py`

**Step 1: Write the failing model test**

Add to `backend/tests/dao/test_models.py` (after `test_terminology_relationship_object_is_nullable`):

```python
def test_terminology_embeddings_table_in_metadata() -> None:
    """ORM metadata includes the terminology_embeddings table."""
    assert "terminology_embeddings" in Base.metadata.tables


def test_terminology_embeddings_has_embedding_column() -> None:
    """Terminology embeddings table has an embedding column."""
    table = _table("terminology_embeddings")
    assert "embedding" in table.columns


def test_terminology_embeddings_entry_model_unique() -> None:
    """Each entry has at most one embedding per model version."""
    assert ("entry_id", "model_version") in _unique_constraint_columns(
        _table("terminology_embeddings")
    )


def test_terminology_embeddings_cascade_delete() -> None:
    """Embedding is deleted when the parent entry is deleted (CASCADE)."""
    table = _table("terminology_embeddings")
    fk = next(c for c in table.foreign_key_constraints if "entry_id" in [p.name for p in c.columns])
    assert fk.ondelete == "CASCADE"
```

**Step 2: Run test — verify it FAILS**

```bash
cd backend
uv run pytest tests/dao/test_models.py::test_terminology_embeddings_table_in_metadata -v
```
Expected: FAIL — table not in metadata.

**Step 3: Add TerminologyEmbedding model**

Add to `backend/src/dao/models.py`, after `TerminologyRelationship` and before end of file:

```python
[已省略 27 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class TerminologyEmbedding(Base):
```

Note: Need to add `from sqlalchemy import Float` to the existing imports in models.py (Float is already imported via `Numeric`? No — check: currently imports `Numeric` but not `Float`; need to add `Float` to the sqlalchemy import line).

**Step 4: Add Float import to models.py**

Modify the sqlalchemy import line to include `Float`:

```python
from sqlalchemy import (
    ...
    Float,
    ForeignKey,
    ...
)
```

**Step 5: Run model tests**

```bash
cd backend
uv run pytest tests/dao/test_models.py -v -k "terminology_embedding"
```
Expected: PASS (4 tests).

**Step 6: Run all existing model tests to verify no regressions**

```bash
cd backend
uv run pytest tests/dao/test_models.py -v
```
Expected: All PASS.

**Step 7: Commit**

```bash
git add backend/src/dao/models.py backend/tests/dao/test_models.py
git commit -m "feat: add TerminologyEmbedding ORM model"
```

---

## Phase C: Vector Repository

### Task C1: Create VectorRepository with similarity search

**Files:**
- Create: `backend/src/dao/vector_repo.py`
- Create: `backend/tests/dao/test_vector_repo.py`

**Step 1: Write the failing repository test**

Create `backend/tests/dao/test_vector_repo.py`:

```python
[已省略 97 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for pgvector similarity search repository."""
```

**Step 2: Run test — verify it FAILS**

```bash
cd backend
uv run pytest tests/dao/test_vector_repo.py -v
```
Expected: FAIL — module not found.

**Step 3: Implement VectorRepository**

Create `backend/src/dao/vector_repo.py`:

```python
[已省略 107 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Vector similarity search repository backed by pgvector."""
```

**Step 4: Run tests — verify they PASS**

```bash
cd backend
uv run pytest tests/dao/test_vector_repo.py -v
```
Expected: PASS (3 tests).

**Step 5: Commit**

```bash
git add backend/src/dao/vector_repo.py backend/tests/dao/test_vector_repo.py
git commit -m "feat: add VectorRepository with cosine similarity search"
```

---

## Phase D: Embedding Provider

### Task D1: Create EmbeddingProvider for model-server

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/providers.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_providers.py`

**Step 1: Write the failing provider test**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_providers.py`:

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for the embedding provider."""
```

**Step 2: Run test — verify it FAILS**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_providers.py -v
```
Expected: FAIL — module not found.

**Step 3: Implement EmbeddingProvider**

Create `backend/src/core/standardize_entities_and_align_knowledge/providers.py`:

```python
[已省略 57 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""External service providers for Phase 3 — embedding generation via model-server."""
```

**Step 4: Run tests — verify they PASS**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_providers.py -v
```
Expected: PASS (3 tests).

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/providers.py \
        backend/tests/core/standardize_entities_and_align_knowledge/test_providers.py
git commit -m "feat: add EmbeddingProvider for model-server embedding generation"
```

---

## Phase E: Terminology Embedding Service

### Task E1: Create TerminologyEmbeddingService

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/embedding_service.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_embedding_service.py`

**Step 1: Write the failing service test**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_embedding_service.py`:

```python
[已省略 93 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for terminology embedding service."""
```

**Step 2: Run test — verify it FAILS**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_embedding_service.py -v
```
Expected: FAIL — module not found.

**Step 3: Implement TerminologyEmbeddingService**

Create `backend/src/core/standardize_entities_and_align_knowledge/embedding_service.py`:

```python
[已省略 112 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Service for generating and querying terminology embeddings via pgvector."""
```

**Step 4: Run tests — verify they PASS**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_embedding_service.py -v
```
Expected: PASS (3 tests).

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/embedding_service.py \
        backend/tests/core/standardize_entities_and_align_knowledge/test_embedding_service.py
git commit -m "feat: add TerminologyEmbeddingService for embedding generation and search"
```

---

## Phase F: Vector Fallback Matcher

### Task F1: Add VectorFallbackMatcher + integrate into Phase 3

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/matchers.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py`

**Step 1: Write the failing test**

Add to `backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py`:

```python
[已省略 65 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

**Step 2: Run test — verify it FAILS**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py -v -k "vector"
```
Expected: FAIL — VectorFallbackMatcher not defined.

**Step 3: Implement VectorFallbackMatcher**

Add to `backend/src/core/standardize_entities_and_align_knowledge/matchers.py`, after `TerminologyMatcher`:

```python
[已省略 52 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class VectorFallbackMatcher:
```

**Step 4: Add optional vector_fallback parameter to TerminologyMatcher**

Modify `TerminologyMatcher.__init__` in `matchers.py`:

```python
class TerminologyMatcher:
    """Apply deterministic source-priority matching against terminology candidates."""

    def __init__(
        self,
        repository: StandardizationRepository,
        vector_fallback: VectorFallbackMatcher | None = None,
    ) -> None:
        self.repository = repository
        self.vector_fallback = vector_fallback
```

Modify `TerminologyMatcher.match()` to use fallback when no deterministic candidates:

In the `match` method, after getting `candidates` from `find_alias_candidates`:

```python
# If deterministic matching found nothing, try vector fallback
if not candidates and self.vector_fallback is not None:
    candidates = await self.vector_fallback.search(candidate)
```

**Step 5: Run all matcher tests**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py -v
```
Expected: All PASS (existing + 3 new vector tests).

**Step 6: Run all Phase 3 tests for regressions**

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/ -v
```
Expected: All PASS.

**Step 7: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/matchers.py \
        backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py
git commit -m "feat: add VectorFallbackMatcher with optional semantic similarity fallback"
```

---

## Phase G: CLI, Docs, Final Verification

### Task G1: Add CLI entry for embedding generation

**Files:**
- Modify: `scripts/import_terminology.py` (or create new script)

**Step 1: Add `--generate-embeddings` flag to import_terminology.py**

Modify `scripts/import_terminology.py` to add:

```python
parser.add_argument("--generate-embeddings", action="store_true",
                    help="Generate pgvector embeddings after import")
```

In `main()`, after importing terminology, when `--generate-embeddings` is set:

```python
[已省略 38 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：if args.generate_embeddings:
```

**Step 2: Verify script parses correctly**

```bash
cd backend
uv run python ../scripts/import_terminology.py --help
```
Expected: `--generate-embeddings` flag shown.

**Step 3: Commit**

```bash
git add scripts/import_terminology.py
git commit -m "feat: add --generate-embeddings flag to terminology import CLI"
```

---

### Task G2: Update documentation

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/README.md`
- Modify: `backend/src/dao/README.md`
- Modify: `progress.txt`

**Step 1: Update Phase 3 README**

Add to `backend/src/core/standardize_entities_and_align_knowledge/README.md`, before "## Unsupported Next Iteration Features":

```markdown
## Vector Similarity Search (pgvector)

Phase 3 supports optional semantic similarity search via pgvector as a fallback
when deterministic matching returns no results.

### Architecture

```text
TerminologyMatcher (deterministic)
    │
    └── no results?
        └── VectorFallbackMatcher
            └── TerminologyEmbeddingService
                ├── EmbeddingProvider → model-server /v1/embeddings
                └── VectorRepository → pgvector <=> cosine distance
```

### Enabling

1. Ensure `pgvector_enabled: true` in PostgreSQL config
2. Run the pgvector migration: `uv run alembic upgrade head`
3. Start model-server on port 8001 with embedding model loaded
4. Generate embeddings: `uv run python scripts/import_terminology.py --generate-embeddings`

### Usage

```python
from src.core.standardize_entities_and_align_knowledge.matchers import (
    TerminologyMatcher,
    VectorFallbackMatcher,
)
from src.core.standardize_entities_and_align_knowledge.embedding_service import (
    TerminologyEmbeddingService,
)

# Wire vector fallback (optional — matcher works without it)
embedding_svc = TerminologyEmbeddingService(...)
vector_matcher = VectorFallbackMatcher(embedding_service=embedding_svc)
matcher = TerminologyMatcher(repository=repo, vector_fallback=vector_matcher)
```

### Tables

- `terminology_embeddings`: embedding vectors indexed by HNSW for cosine similarity search

### Performance

- HNSW index with m=16, ef_construction=200 provides fast approximate nearest neighbor search
- Embedding generation is batched (configurable batch_size, default 10)
- Consider running embedding generation during off-peak hours for large terminology databases
```

**Step 2: Update DAO README**

Add to `backend/src/dao/README.md` models table:

```
| `TerminologyEmbedding` | `terminology_embeddings` | Vector embeddings for terminology entries with HNSW index for cosine similarity search. |
```

Add to "Usage Patterns" section:

```markdown
### Vector Similarity Search

```python
from src.dao.vector_repo import VectorRepository

repo = VectorRepository(session)
results = await repo.search_similar(
    entity_type="gene",
    embedding=[0.1] * 1536,
    limit=10,
)
```
```

**Step 3: Update progress.txt**

```
[2026-05-25] pgvector vector database: extension, migration, model, VectorRepository, EmbeddingProvider, TerminologyEmbeddingService, VectorFallbackMatcher, CLI, docs [completed]
```

**Step 4: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/README.md \
        backend/src/dao/README.md \
        progress.txt
git commit -m "docs: add pgvector vector database documentation"
```

---

### Task G3: Final verification

**Step 1: Full lint check**

```bash
cd backend
uv run ruff check src/dao/ src/core/standardize_entities_and_align_knowledge/ tests/dao/ tests/core/standardize_entities_and_align_knowledge/
```
Expected: No errors.

**Step 2: Run all affected test suites**

```bash
cd backend
uv run pytest tests/dao/ tests/core/standardize_entities_and_align_knowledge/ \
    -v --tb=short
```
Expected: All PASS.

**Step 3: Verify migration chain completeness**

```bash
cd backend
uv run alembic -c database/alembic.ini history
```
Expected: `4a82b5793055` → `add_terminology_20260525` → `<pgvector_revision>` (head).

**Step 4: Commit**

```bash
git add -A
git commit -m "test: final verification of pgvector implementation passes"
```

---

## Summary of All Deliverables

| Phase | Files Created | Files Modified |
|-------|-------------|---------------|
| A — Audit | — | (read-only verification) |
| B1 — Dependency | — | `pyproject.toml`, `connection.py` |
| B2 — Migration | `test_pgvector_migration.py`, migration `.py` | — |
| B3 — Model | — | `models.py`, `test_models.py` |
| C1 — Repo | `vector_repo.py`, `test_vector_repo.py` | — |
| D1 — Provider | `providers.py`, `test_providers.py` | — |
| E1 — Service | `embedding_service.py`, `test_embedding_service.py` | — |
| F1 — Matcher | — | `matchers.py`, `test_matchers.py` |
| G1 — CLI | — | `import_terminology.py` |
| G2 — Docs | — | Phase 3 `README.md`, DAO `README.md`, `progress.txt` |

**9 new files, 8 modified files. 7 commits.**
