# Standardization Precise And Similarity Matching Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Split Phase 3 entity standardization into precise matching and similarity matching submodules, with semantic matching backed by model-server embeddings/rerank and PostgreSQL pgvector.

**Architecture:** Keep `backend/src/core/standardize_entities_and_align_knowledge/` as the Phase 3 vertical slice. Move deterministic alias matching into `precise_match/`, add `similarity_match/` for model-server inference plus pgvector candidate retrieval, and wire an exact-first hybrid matcher through the existing facade. The orchestrator-facing API remains stable: callers still use `EntityStandardizationService.run_dual_result()`.

**Tech Stack:** Python 3.12, dataclasses, Pydantic settings, SQLAlchemy 2 async ORM, Alembic, PostgreSQL pgvector, httpx, model-server `/v1/embeddings` and `/v1/rerank`, pytest, uv, Ruff

---

**Status:** planned
**Created:** 2026-05-25
**Completed:** N/A
**PR:** N/A

## Prerequisites

- Use a dedicated worktree before implementation because this is a medium backend refactor.
- Use @test-driven-development for each task.
- Use @systematic-debugging for unexpected failures.
- Use @verification-before-completion before claiming completion.
- Use @module-guide after implementation and tests pass.
- Use @doc-organize after documentation updates.
- Do not stage or modify unrelated dirty worktree files. Current known unrelated file: `backend/tests/scripts/test_e2e_standardize_entities.py`.
- All Python dependency changes must use `uv`; do not use system `pip`.

## Context From Current Code

- Existing deterministic Phase 3 code lives in `backend/src/core/standardize_entities_and_align_knowledge/`.
- `matchers.py` currently owns deterministic alias matching and should become a compatibility wrapper plus hybrid matcher entry point.
- `repositories.py::find_alias_candidates()` is the precise lookup boundary and should stay available for exact matching.
- `backend/services/model-server` already exposes `POST /v1/embeddings` and `POST /v1/rerank`.
- Backend config already has `cfg.embedding`, `cfg.rerank`, `cfg.model_server_url`, and `cfg.postgresql.pgvector_enabled`.
- Existing Phase 3 MVP intentionally excluded vectors; this plan extends that completed MVP rather than replacing it.
- Old-version search found RAG-style vector usage under `backend/.old_version/src/domain/agent/workflow.py`, but no reusable typed Phase 3 standardization module.

## Confirmed Decisions

- Vector database: PostgreSQL + pgvector.
- Semantic inference provider: `backend/services/model-server`.
- Embedding endpoint: `POST {base_url}/v1/embeddings`.
- Rerank endpoint: `POST {base_url}/v1/rerank`.
- Default embedding model/dimension should align with model-server defaults: `Qwen/Qwen3-Embedding-0.6B`, dimension `1024`.
- Default rerank model should align with model-server default: `BAAI/bge-reranker-v2-m3`.
- Precise matching remains authoritative. Similarity matching only runs when precise matching returns `unmapped`.
- Deterministic `ambiguous` matches are not auto-resolved by semantic matching in this iteration.
- Similarity matches persist as existing `MatchStatus.STANDARDIZED` when accepted, with `match_method="similarity"` and score metadata in `raw_payload`.
- If semantic retrieval or model-server inference fails for one candidate, return the precise `unmapped` result with a semantic-failure rationale; do not abort the document run.

## Target Module Layout

```text
backend/src/core/standardize_entities_and_align_knowledge/
├── precise_match/
│   ├── __init__.py
│   └── core.py
├── similarity_match/
│   ├── __init__.py
│   ├── contracts.py
│   ├── core.py
│   ├── indexer.py
│   ├── providers.py
│   └── repositories.py
├── api.py
├── contracts.py
├── core.py
├── matchers.py
└── repositories.py
```

## Task 1: Align Model Config And Add pgvector Dependency

**Files:**
- Modify: `backend/pyproject.toml`
- Modify: `backend/uv.lock`
- Modify: `backend/src/core/config.py`
- Modify: `backend/tests/core/test_config.py`

**Step 1: Write the failing config test**

Append to `backend/tests/core/test_config.py`:

```python
def test_standardization_similarity_model_defaults_match_model_server() -> None:
    """Backend semantic matching defaults align with model-server defaults."""
    from src.core.config import Settings

    settings = Settings()

    assert settings.embedding.base_url == ""
    assert settings.embedding.model == "Qwen/Qwen3-Embedding-0.6B"
    assert settings.embedding.dimension == 1024
    assert settings.rerank.model == "BAAI/bge-reranker-v2-m3"
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/test_config.py::test_standardization_similarity_model_defaults_match_model_server -v
```

Expected: FAIL because backend embedding/rerank defaults are currently empty or dimension `1536`.

**Step 3: Add the dependency with uv**

Run:

```bash
cd backend
uv add pgvector
```

Expected: `backend/pyproject.toml` and `backend/uv.lock` update. Do not manually install with `pip`.

**Step 4: Update config defaults**

In `backend/src/core/config.py`, update only embedding/rerank defaults:

```python
class EmbeddingConfig(BaseModel):
    """Embedding model."""

    base_url: str = ""
    model: str = "Qwen/Qwen3-Embedding-0.6B"
    dimension: int = 1024
    batch_size: int = 10


class RerankConfig(BaseModel):
    """Rerank model."""

    base_url: str = ""
    model: str = "BAAI/bge-reranker-v2-m3"
    top_k: int = 10
    score_threshold: float = 0.7
```

Also update the flat fields:

```python
embedding_model: str = "Qwen/Qwen3-Embedding-0.6B"
embedding_dimension: int = 1024
rerank_model: str = "BAAI/bge-reranker-v2-m3"
```

**Step 5: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/test_config.py::test_standardization_similarity_model_defaults_match_model_server -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/pyproject.toml backend/uv.lock backend/src/core/config.py backend/tests/core/test_config.py
git commit -m "chore(standardization): add pgvector dependency"
```

## Task 2: Add pgvector ORM Model And Migration

**Files:**
- Modify: `backend/src/dao/models.py`
- Modify: `backend/tests/dao/test_models.py`
- Create: `database/migrations/versions/2026-05-25_add_terminology_embeddings_pgvector.py`
- Modify: `backend/tests/dao/test_alembic_migration.py`

**Step 1: Write failing ORM tests**

Update `EXPECTED_TABLES` in `backend/tests/dao/test_models.py` to include:

```python
"terminology_embeddings",
```

Append:

```python
def test_terminology_embeddings_table_exists() -> None:
    """Terminology embeddings are stored separately from source aliases."""
    table = _table("terminology_embeddings")

    assert table.c.entry_id.nullable is False
    assert table.c.embedding_text_hash.nullable is False
    assert table.c.embedding_model.nullable is False


def test_terminology_embeddings_unique_text_per_model() -> None:
    """One embedding row exists per terminology entry/text/model tuple."""
    table = _table("terminology_embeddings")

    assert (
        "entry_id",
        "embedding_text_hash",
        "embedding_model",
    ) in _unique_constraint_columns(table)
```

**Step 2: Run ORM tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/dao/test_models.py::test_terminology_embeddings_table_exists tests/dao/test_models.py::test_terminology_embeddings_unique_text_per_model -v
```

Expected: FAIL because the ORM model does not exist.

**Step 3: Add the ORM model**

In `backend/src/dao/models.py`, import pgvector:

```python
from pgvector.sqlalchemy import Vector
```

Add after `TerminologyRelationship`:

```python
[已省略 29 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class TerminologyEmbedding(Base, TimestampMixin):
```

**Step 4: Run ORM tests to verify they pass**

Run:

```bash
cd backend
uv run pytest tests/dao/test_models.py -v
```

Expected: PASS.

**Step 5: Write failing migration tests**

In `backend/tests/dao/test_alembic_migration.py`, add a loader:

```python
def _load_embedding_revision_module():
    """Load the terminology embedding migration revision as a Python module."""
    import importlib.util

    revision_paths = list(VERSIONS_DIR.glob("*add_terminology_embeddings_pgvector.py"))
    assert len(revision_paths) == 1
    revision_path = revision_paths[0]
    spec = importlib.util.spec_from_file_location("add_terminology_embeddings_pgvector", revision_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
```

Add tests:

```python
[已省略 34 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_head_revision_points_to_pgvector_embeddings() -> None:
```

Update the existing `test_head_revision_points_to_terminology_schema()` so it verifies the revision chain rather than the final head, or rename it to `test_terminology_revision_extends_initial_schema()` and assert the terminology revision still has down revision `4a82b5793055`.

**Step 6: Run migration tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/dao/test_alembic_migration.py::test_head_revision_points_to_pgvector_embeddings tests/dao/test_alembic_migration.py::test_embedding_migration_creates_pgvector_extension -v
```

Expected: FAIL because the migration file does not exist.

**Step 7: Add the migration**

Create `database/migrations/versions/2026-05-25_add_terminology_embeddings_pgvector.py`:

```python
[已省略 77 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""add terminology embeddings pgvector table
```

**Step 8: Run migration tests to verify they pass**

Run:

```bash
cd backend
uv run pytest tests/dao/test_alembic_migration.py tests/dao/test_models.py -v
```

Expected: PASS.

**Step 9: Commit**

```bash
git add backend/src/dao/models.py backend/tests/dao/test_models.py backend/tests/dao/test_alembic_migration.py database/migrations/versions/2026-05-25_add_terminology_embeddings_pgvector.py
git commit -m "feat(standardization): add terminology embedding table"
```

## Task 3: Extend Typed Match Contracts

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/contracts.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_contracts.py`

**Step 1: Write failing contract tests**

Append to `backend/tests/core/standardize_entities_and_align_knowledge/test_contracts.py`:

```python
[已省略 42 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_entity_match_defaults_to_precise_method() -> None:
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_contracts.py::test_entity_match_defaults_to_precise_method tests/core/standardize_entities_and_align_knowledge/test_contracts.py::test_similarity_candidate_contract_is_typed -v
```

Expected: FAIL because the new contract types do not exist.

**Step 3: Add contract types**

In `contracts.py`, add:

```python
class MatchMethod(str, Enum):
    """How an entity match was produced."""

    PRECISE = "precise"
    SIMILARITY = "similarity"
```

Add:

```python
@dataclass(frozen=True)
class SimilarityCandidate:
    """Semantic retrieval candidate returned from pgvector and rerank."""

    terminology: TerminologyCandidate
    embedding_text: str
    vector_distance: float
    rerank_score: float | None = None
```

Extend `EntityMatch` by adding defaulted fields at the end:

```python
    match_method: MatchMethod = MatchMethod.PRECISE
    similarity_score: float | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)
```

**Step 4: Run tests to verify they pass**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_contracts.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/contracts.py backend/tests/core/standardize_entities_and_align_knowledge/test_contracts.py
git commit -m "feat(standardization): add semantic match contracts"
```

## Task 4: Move Deterministic Matcher Into precise_match

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/precise_match/__init__.py`
- Create: `backend/src/core/standardize_entities_and_align_knowledge/precise_match/core.py`
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/matchers.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_precise_match.py`

**Step 1: Write failing direct-import test**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_precise_match.py`:

```python
[已省略 53 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for precise deterministic terminology matching."""
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_precise_match.py -v
```

Expected: FAIL because `precise_match.core` does not exist.

**Step 3: Move matcher code**

Create `backend/src/core/standardize_entities_and_align_knowledge/precise_match/__init__.py`:

```python
"""Precise deterministic terminology matching."""

from src.core.standardize_entities_and_align_knowledge.precise_match.core import PreciseTerminologyMatcher

__all__ = ["PreciseTerminologyMatcher"]
```

Create `backend/src/core/standardize_entities_and_align_knowledge/precise_match/core.py` by moving the existing `TerminologyMatcher` implementation from `matchers.py` and renaming the class:

```python
[已省略 105 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Precise deterministic terminology matching rules for Phase 3."""
```

Replace `backend/src/core/standardize_entities_and_align_knowledge/matchers.py` with compatibility exports for now:

```python
"""Matcher facade exports for Phase 3 standardization."""
from __future__ import annotations

from src.core.standardize_entities_and_align_knowledge.precise_match.core import (
    ALIAS_TYPE_PRIORITY,
    PreciseTerminologyMatcher,
)

TerminologyMatcher = PreciseTerminologyMatcher

__all__ = ["ALIAS_TYPE_PRIORITY", "PreciseTerminologyMatcher", "TerminologyMatcher"]
```

**Step 4: Run matcher tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py tests/core/standardize_entities_and_align_knowledge/test_precise_match.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/matchers.py backend/src/core/standardize_entities_and_align_knowledge/precise_match backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py backend/tests/core/standardize_entities_and_align_knowledge/test_precise_match.py
git commit -m "refactor(standardization): split precise matcher"
```

## Task 5: Add Model-Server Embedding And Rerank Providers

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/__init__.py`
- Create: `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/contracts.py`
- Create: `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/providers.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_providers.py`

**Step 1: Write failing provider tests**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_providers.py`:

```python
[已省略 73 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for model-server semantic matching providers."""
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_providers.py -v
```

Expected: FAIL because `similarity_match.providers` does not exist.

**Step 3: Add typed provider contracts**

Create `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/__init__.py`:

```python
"""Semantic similarity matching for Phase 3 entity standardization."""
```

Create `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/contracts.py`:

```python
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Typed contracts for semantic similarity matching providers."""
```

**Step 4: Add model-server providers**

Create `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/providers.py`:

```python
[已省略 99 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Model-server providers for semantic standardization matching."""
```

**Step 5: Run provider tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_providers.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/similarity_match backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_providers.py
git commit -m "feat(standardization): add semantic model providers"
```

## Task 6: Add pgvector Similarity Repository

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/repositories.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_repositories.py`

**Step 1: Write failing repository tests**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_repositories.py`:

```python
[已省略 48 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for pgvector terminology similarity repository."""
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_repositories.py -v
```

Expected: FAIL because repository does not exist.

**Step 3: Add repository implementation**

Create `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/repositories.py`:

```python
[已省略 69 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""pgvector repository for terminology semantic retrieval."""
```

**Step 4: Run repository tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_repositories.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/similarity_match/repositories.py backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_repositories.py
git commit -m "feat(standardization): add pgvector candidate retrieval"
```

## Task 7: Add Terminology Embedding Index Builder

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/indexer.py`
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/api.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_indexer.py`
- Create: `scripts/build_terminology_embeddings.py`

**Step 1: Write failing indexer tests**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_indexer.py`:

```python
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for terminology embedding index building."""
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_indexer.py -v
```

Expected: FAIL because `similarity_match.indexer` does not exist.

**Step 3: Add indexer helpers and service skeleton**

Create `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/indexer.py`:

```python
[已省略 73 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Build pgvector embeddings for imported terminology entries."""
```

Implementation note for the engineer: after this skeleton passes helper tests, add one follow-up test that `TerminologyEmbeddingIndexer.build()` stages embeddings with a fake session/provider. If unique conflicts appear in integration testing, change this to PostgreSQL `INSERT ... ON CONFLICT DO UPDATE`; do not add that complexity before a test requires it.

**Step 4: Add public API helper**

In `backend/src/core/standardize_entities_and_align_knowledge/api.py`, add:

```python
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：async def build_terminology_embeddings(*, cfg: Any) -> int:
```

**Step 5: Add CLI wrapper**

Create `scripts/build_terminology_embeddings.py`:

```python
"""Build pgvector embeddings for imported terminology entries."""
from __future__ import annotations

import asyncio

from src.core.config import get_config
from src.core.standardize_entities_and_align_knowledge.api import build_terminology_embeddings


async def main() -> None:
    """Run terminology embedding index build."""
    count = await build_terminology_embeddings(cfg=get_config())
    print(f"Built {count} terminology embeddings")


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 6: Run indexer tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_indexer.py tests/core/standardize_entities_and_align_knowledge/test_api.py -v
```

Expected: PASS after adding or adjusting API tests for `build_terminology_embeddings()`.

**Step 7: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/api.py backend/src/core/standardize_entities_and_align_knowledge/similarity_match/indexer.py backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_indexer.py backend/tests/core/standardize_entities_and_align_knowledge/test_api.py scripts/build_terminology_embeddings.py
git commit -m "feat(standardization): add terminology embedding indexer"
```

## Task 8: Add Similarity Matcher

**Files:**
- Create: `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/core.py`
- Create: `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_match.py`

**Step 1: Write failing similarity matcher tests**

Create `backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_match.py`:

```python
[已省略 87 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Tests for semantic similarity terminology matching."""
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_match.py -v
```

Expected: FAIL because `similarity_match.core` does not exist.

**Step 3: Implement similarity matcher**

Create `backend/src/core/standardize_entities_and_align_knowledge/similarity_match/core.py`:

```python
[已省略 133 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Semantic similarity matcher for Phase 3 standardization."""
```

This helper returns `list[dict[str, object]]`, not a function-level bare `dict` return. That satisfies the project rule against `-> dict` return annotations.

**Step 4: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_similarity_match.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/similarity_match/core.py backend/tests/core/standardize_entities_and_align_knowledge/test_similarity_match.py
git commit -m "feat(standardization): add semantic similarity matcher"
```

## Task 9: Add Hybrid Matcher And Facade Wiring

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/matchers.py`
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/api.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_api.py`

**Step 1: Write failing hybrid matcher tests**

Append to `backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py`:

```python
[已省略 79 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class FakePreciseMatcher:
```

Add imports:

```python
from src.core.standardize_entities_and_align_knowledge.contracts import EntityMatch, MatchMethod
from src.core.standardize_entities_and_align_knowledge.matchers import HybridTerminologyMatcher
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py::test_hybrid_matcher_uses_similarity_for_unmapped_precise_result tests/core/standardize_entities_and_align_knowledge/test_matchers.py::test_hybrid_matcher_does_not_override_precise_standardized_result -v
```

Expected: FAIL because `HybridTerminologyMatcher` does not exist.

**Step 3: Implement hybrid matcher**

Update `backend/src/core/standardize_entities_and_align_knowledge/matchers.py`:

```python
[已省略 37 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Matcher facade exports for Phase 3 standardization."""
```

**Step 4: Wire facade to hybrid matcher**

In `backend/src/core/standardize_entities_and_align_knowledge/api.py`, change imports:

```python
from src.core.standardize_entities_and_align_knowledge.matchers import HybridTerminologyMatcher
from src.core.standardize_entities_and_align_knowledge.precise_match.core import PreciseTerminologyMatcher
from src.core.standardize_entities_and_align_knowledge.similarity_match.core import (
    SimilarityMatchConfig,
    SimilarityTerminologyMatcher,
)
from src.core.standardize_entities_and_align_knowledge.similarity_match.providers import (
    ModelServerEmbeddingProvider,
    ModelServerRerankProvider,
)
from src.core.standardize_entities_and_align_knowledge.similarity_match.repositories import (
    PgvectorTerminologyRepository,
)
```

In `run_dual_result()`, replace matcher construction:

```python
[已省略 28 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：repository = StandardizationRepository(self._session)
```

**Step 5: Add/adjust API wiring test**

In `backend/tests/core/standardize_entities_and_align_knowledge/test_api.py`, add a test that monkeypatches `HybridTerminologyMatcher`, `PreciseTerminologyMatcher`, and `SimilarityTerminologyMatcher` and verifies the facade constructs the hybrid matcher. Keep the test isolated from live model-server.

**Step 6: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_matchers.py tests/core/standardize_entities_and_align_knowledge/test_api.py -v
```

Expected: PASS.

**Step 7: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/matchers.py backend/src/core/standardize_entities_and_align_knowledge/api.py backend/tests/core/standardize_entities_and_align_knowledge/test_matchers.py backend/tests/core/standardize_entities_and_align_knowledge/test_api.py
git commit -m "feat(standardization): wire hybrid terminology matcher"
```

## Task 10: Persist Match Method And Semantic Rationale

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/repositories.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_repositories.py`

**Step 1: Write failing persistence test**

Append to `backend/tests/core/standardize_entities_and_align_knowledge/test_repositories.py`:

```python
[已省略 30 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

Add import:

```python
from src.core.standardize_entities_and_align_knowledge.contracts import MatchMethod
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_repositories.py::test_upsert_normalized_entity_persists_similarity_rationale -v
```

Expected: FAIL because repository raw payload does not include match method and similarity metadata.

**Step 3: Update repository payload**

In `upsert_normalized_entity()`, build a shared payload:

```python
payload = {
    "candidate_id": match.candidate.candidate_id,
    "rationale": match.rationale,
    "match_method": match.match_method.value,
    "similarity_score": match.similarity_score,
    "terminology_candidate_ids": [candidate.entry_id for candidate in match.terminology_candidates],
    **match.raw_payload,
}
```

Use `payload` when creating and updating `NormalizedEntity.raw_payload`.

**Step 4: Run repository tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_repositories.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/repositories.py backend/tests/core/standardize_entities_and_align_knowledge/test_repositories.py
git commit -m "feat(standardization): persist semantic match rationale"
```

## Task 11: Add End-To-End Semantic Fallback Coverage

**Files:**
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_integration.py`
- Modify: `backend/tests/core/standardize_entities_and_align_knowledge/test_core.py`

**Step 1: Write failing service-level integration test**

Add an integration-style test using fake matchers/repository so no live model-server or PostgreSQL instance is required:

```python
[已省略 36 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

**Step 2: Run test to verify current behavior**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge/test_core.py::test_standardization_service_counts_similarity_standardized_match -v
```

Expected: PASS if previous tasks are correct. If it fails, fix the minimal service incompatibility.

**Step 3: Add a facade-level semantic wiring test**

In `test_integration.py`, add a test that monkeypatches the similarity matcher to return a semantic match and verifies `EntityStandardizationService.run_dual_result()` returns `standardized_count == 1`. Reuse the existing dual-result fixture helpers in that file; do not call live model-server.

**Step 4: Run Phase 3 tests**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/tests/core/standardize_entities_and_align_knowledge/test_core.py backend/tests/core/standardize_entities_and_align_knowledge/test_integration.py
git commit -m "test(standardization): cover semantic fallback flow"
```

## Task 12: Update Module Documentation And Progress

**Files:**
- Modify: `backend/src/core/standardize_entities_and_align_knowledge/README.md`
- Modify: `progress.txt`
- Optional after implementation: create/update `docs/active/<module-guide-name>.md` through @module-guide if that skill chooses an external docs path.

**Step 1: Update README**

Revise the architecture section to show:

```text
StandardizationService
  -> HybridTerminologyMatcher
     -> precise_match.PreciseTerminologyMatcher
     -> similarity_match.SimilarityTerminologyMatcher
        -> model-server /v1/embeddings
        -> terminology_embeddings pgvector retrieval
        -> model-server /v1/rerank
```

Add usage docs:

```bash
cd backend
uv run ../scripts/build_terminology_embeddings.py
```

Document operational prerequisites:

- `database/migrations` must be upgraded through `add_terminology_embeddings_20260525`.
- PostgreSQL must have pgvector available.
- model-server must be reachable at `EMBEDDING_BASE_URL` or `MODEL_SERVER_URL`.
- `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION`, and the pgvector column dimension must match.

**Step 2: Add progress entry**

Append:

```text
[2026-05-25] [Phase 3 precise/similarity matching split with pgvector semantic fallback implemented] [done]
```

**Step 3: Run doc and code verification**

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge tests/dao/test_models.py tests/dao/test_alembic_migration.py tests/core/test_config.py -v
uv run ruff check src tests
```

Expected: all targeted tests pass and Ruff reports no errors.

**Step 4: Use module-guide and doc-organize**

After tests pass:

- Use @module-guide for `backend/src/core/standardize_entities_and_align_knowledge`.
- Use @doc-organize because docs changed.

**Step 5: Commit**

```bash
git add backend/src/core/standardize_entities_and_align_knowledge/README.md progress.txt
git commit -m "docs(standardization): document semantic matching split"
```

## Final Verification

Run:

```bash
cd backend
uv run pytest tests/core/standardize_entities_and_align_knowledge tests/dao/test_models.py tests/dao/test_alembic_migration.py tests/core/test_config.py -v
uv run ruff check src tests
```

Expected:

- Phase 3 standardization tests pass.
- DAO model and migration tests pass.
- Config tests pass.
- Ruff has zero violations.

Optional live smoke test when PostgreSQL and model-server are running:

```bash
cd backend
uv run ../scripts/build_terminology_embeddings.py
```

Expected:

- CLI prints `Built <N> terminology embeddings`.
- No model-server or pgvector errors.

## Rollback Notes

- The new pgvector table is additive; rollback drops only `terminology_embeddings`.
- Compatibility alias `TerminologyMatcher = PreciseTerminologyMatcher` preserves existing imports while the hybrid matcher is introduced.
- If model-server is unavailable, semantic matching should degrade to precise `unmapped` behavior rather than breaking the run.

