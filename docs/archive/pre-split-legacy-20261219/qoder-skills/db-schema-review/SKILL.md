---
name: db-schema-review
description: Systematic database schema review — explore tables/models, analyze query patterns, identify missing indexes/N+1/lazy-loading risks, implement fixes across ORM/migration/query layers
source: auto-skill
extracted_at: '2026-06-08T05:05:52.251Z'
---

# Database Schema Review & Optimization

Systematic methodology for auditing a PostgreSQL schema (via SQLAlchemy ORM) and fixing performance/robustness gaps.

## When to trigger

- User asks to review, audit, or optimize database tables
- Performance issues suspected in data-access layer
- Before a major feature that adds significant query load

## Procedure

### Phase 1: Full Inventory

Gather the complete picture before making any changes:

1. **ORM models**: read the main models file — list all tables, columns, indexes, constraints, relationships.
2. **Non-ORM tables**: check for tables using standalone `MetaData()` (read projections, search indexes). These live outside Alembic autogenerate.
3. **Migrations**: list all migration files, verify the revision chain is unbroken, identify the current `head` revision.
4. **DAO layer**: read all repository/cache files to understand access patterns.
5. **Redis cache**: check cache key structure, TTLs, invalidation strategy.

Use a subagent with `thoroughness: very thorough` to explore all of the above in parallel.

### Phase 2: Query Pattern Analysis

**Grep the entire codebase** for actual database access patterns:

```bash
grep -rn "select(" backend/src/
grep -rn "\.where(" backend/src/
grep -rn "\.join(" backend/src/
grep -rn "\.order_by(" backend/src/
grep -rn "\.group_by(" backend/src/
grep -rn "session.execute" backend/src/
```

For each query found, record:
- Table(s) involved
- WHERE columns (check against existing indexes)
- ORDER BY columns (check for covering composite indexes)
- JOIN conditions (check FK/index support)

### Phase 3: Issue Identification

Check these categories systematically:

#### 3.1 Missing Indexes

| Pattern | Index Type | Example |
|---|---|---|
| JSONB field in WHERE/ORDER BY | B-tree expression index | `(active_payload->>'group_id')` |
| JSONB array with `?|` overlap | GIN index | `gene_ids USING gin` |
| WHERE col + ORDER BY col | Composite B-tree | `(session_id, created_at)` |
| WHERE col + ORDER BY col DESC | Composite with DESC | `(run_id, created_at DESC)` |
| Standalone column lookup not covered by composite | B-tree single column | `external_id` when composite is `(source_db, external_id)` |

**Key rule**: a composite index `(A, B)` does NOT cover queries filtering only on `B`. Check leading column.

#### 3.2 N+1 Query Detection

Look for **loops containing SELECT queries**:

```python
# BAD — N+1 pattern
for row in items:
    existing = (await session.execute(select(Model).where(...))).first()

# GOOD — batch preload
keys = [(row.a, row.b) for row in items]
batch = await session.execute(
    select(Model).where(tuple_(Model.a, Model.b).in_(keys))
)
lookup = {(m.a, m.b): m for m in batch.scalars().all()}
for row in items:
    existing = lookup.get((row.a, row.b))
```

Also check for ORM `relationship()` attribute access inside loops (implicit lazy loading).

#### 3.3 Lazy Loading Protection

All `relationship()` definitions should include `lazy="raise"` to prevent accidental implicit SELECT queries:

```python
# GOOD — explicit loading enforced
identifiers = relationship(back_populates="source_document", cascade="all, delete-orphan", lazy="raise")
```

If code needs to traverse a relationship, use `selectinload()` or explicit `select()` + `.join()`.

### Phase 4: Write Review Report

Create `docs/reviews/YYYY-MM-DD-database-schema-review.md` with:
- Overall assessment (strengths + weaknesses)
- Categorized issues (Critical / Medium / Low)
- For each issue: table, column, query location, suggested fix
- Summary table of all changes planned
- Existing strengths worth noting (no action needed)

### Phase 5: Implement Fixes

#### 5.1 ORM Model Indexes

Add to `__table_args__` in models.py:

```python
# Expression index on JSONB field
Index("ix_table_group_id", text("(active_payload ->> 'group_id')")),

# Composite with DESC (requires sa.text for the DESC column)
Index("ix_table_run_created", "processing_run_id", text("created_at DESC")),

# Standard composite
Index("ix_table_session_created", "chat_session_id", "created_at"),
```

#### 5.2 Non-ORM Table Indexes (search index, read projections)

Add to the standalone `Table()` definition in the repo file (e.g. `search_index_repo.py`):

```python
Index("ix_search_pmid", "pmid"),
Index("ix_search_gene_ids", "gene_ids", postgresql_using="gin"),
```

#### 5.3 N+1 Fix

Replace per-row SELECT with batch `tuple_.in_()` pattern (see Phase 3.2 above).

#### 5.4 Lazy Loading

Add `lazy="raise"` to all `relationship()` calls in models.py.

### Phase 6: Alembic Migration

Create migration file: `database/migrations/versions/YYYY-MM-DD_add_performance_indexes.py`

**Critical syntax rules for migration files:**
- Import: `import sqlalchemy as sa` then `from alembic import op`
- Expression indexes: use `sa.text("...")` — NOT `op.text()`
- GIN indexes: use `postgresql_using="gin"` parameter
- Always write both `upgrade()` and `downgrade()` with matching `drop_index()` calls

```python
def upgrade() -> None:
    op.create_index("ix_name", "table", [sa.text("(jsonb_col ->> 'key')")])
    op.create_index("ix_gin", "table", ["jsonb_array_col"], postgresql_using="gin")

def downgrade() -> None:
    op.drop_index("ix_gin", table_name="table")
    op.drop_index("ix_name", table_name="table")
```

### Phase 7: Update Tests

- **Head revision test**: update the expected `head.revision` and `head.down_revision` values in the migration test file.
- **Model tests**: add assertions for new indexes if the test file checks `__table_args__` or index existence.
- **Query tests**: verify existing tests still pass after N+1 refactor.

### Phase 8: Verify

```bash
# Lint all modified files
uv run ruff check src/dao/ src/core/.../repositories.py tests/dao/

# Run DAO model tests
uv run pytest tests/dao/postgresql/test_models.py tests/dao/postgresql/test_alembic_migration.py -v

# Run affected feature tests
uv run pytest tests/core/<feature>/ -v

# Verify migration SQL (offline mode, no live DB needed)
uv run alembic -c database/alembic.ini upgrade head --sql
```

### Phase 9: Round-2 Deep Review (Post-Implementation)

After initial fixes, re-review the codebase for issues introduced or exposed by the changes:

#### 9.1 Redundant Index Cleanup

When adding composite indexes, check if existing single-column indexes become redundant:

```
Existing: ix_table_col_a ON (a)
New:      ix_table_composite ON (a, b)
→ ix_table_col_a is fully covered (leftmost prefix), DROP it
```

**Drop pattern** in models.py — remove the `Index(...)` line.
**Drop pattern** in migration — add `op.drop_index("ix_name", table_name="table")`.
**Downgrade** must re-create the dropped indexes.

#### 9.2 Migration Safety

Add `SET lock_timeout` at the start of `upgrade()` to prevent long lock holds on production:

```python
_LOCK_TIMEOUT_MS = 30_000

def upgrade() -> None:
    op.execute(f"SET lock_timeout = '{_LOCK_TIMEOUT_MS}ms'")
    # ... index creation ...
```

#### 9.3 Batch Query Chunking

`tuple_().in_(tuples)` hits PostgreSQL's 65535 parameter limit with large inputs. Add chunking:

```python
_BATCH_SIZE = 5000  # safe margin for 4-col tuples
for start in range(0, len(identity_tuples), _BATCH_SIZE):
    chunk = identity_tuples[start:start + _BATCH_SIZE]
    stmt = select(Model).where(tuple_(Model.a, Model.b, ...).in_(chunk))
    result = await session.execute(stmt)
    for item in result.scalars().all():
        lookup[(item.a, item.b)] = item
```

#### 9.4 JSONB WHERE Filter for Recovery Queries

Never do `SELECT * FROM table` then filter in Python when the filter column is JSONB. Use expression-based WHERE:

```python
# BAD — full table scan, loads all JSONB into memory
result = await session.execute(select(PipelineRunState))
for record in result.scalars().all():
    state = Model.validate(record.state_json)
    if state.status in ("pending", "running"): ...

# GOOD — DB filters, only matching rows loaded
result = await session.execute(
    select(PipelineRunState).where(
        PipelineRunState.state_json["status_field"].astext.in_(("pending", "running"))
    )
)
```

Pair with a JSONB expression index: `Index("ix_table_status", text("(state_json ->> 'status_field')"))`.

#### 9.5 Error Phase / State Derivation

When marking runs as FAILED, derive the error context from persisted state rather than hardcoding defaults:

```python
# BAD — always reports phase 0 even if pipeline crashed in phase 3
state.error_phase = 0

# GOOD — inspect per-phase status fields
def _derive_error_phase(state) -> int:
    for phase_num in (3, 2, 1):
        detail = getattr(state, f"phase_{phase_num}_status", None)
        if detail is not None and detail.status == PhaseStatus.RUNNING:
            return phase_num
    return 0
```

#### 9.6 Timezone-Aware Timestamps

Always use `datetime.now(timezone.utc)`, never bare `datetime.now()`. JSONB payloads stored alongside timezone-aware DB columns will cause comparison errors if naive.

#### 9.7 Duplicate Log Prevention

Check that callers and callees don't both log the same event. Common pattern:

```python
# Callee already logs:
logger.warning("Recovered {} orphaned run(s)", count)

# Caller should NOT also log:
logger.info("Recovered {} orphaned pipeline run(s)", recovered)  # ← remove this
```

#### 9.8 Liskov Substitution for Dual Implementations

When a class has two implementations (test vs. production), both must expose the same interface. Add stub methods to the test implementation:

```python
class TestPersistence:
    async def recover_orphaned_runs(self) -> int:
        raise NotImplementedError("Use SessionBoundPersistence for crash recovery")
```

## Gotchas & Lessons Learned

1. **Test paths**: pytest test files may live under `tests/dao/postgresql/`, not `tests/dao/`. Use `glob` to find them.
2. **`sa.text()` vs `op.text()`**: In Alembic migration `upgrade()` functions, use `sa.text()` for expression index columns. `op.text()` does not exist.
3. **Separate MetaData tables**: Indexes on read-projection tables (e.g. `frontend_search_index`) go in the repo file where the `Table()` is defined, NOT in models.py.
4. **Pre-existing test failures**: Some test failures may be pre-existing bugs unrelated to your changes. Check `git stash` + re-run to confirm.
5. **`tuple_.in_()` requires import**: `from sqlalchemy import tuple_` — easy to forget.
6. **Composite index column order**: `(A, B)` covers `WHERE A = x` and `WHERE A = x AND B = y`, but NOT `WHERE B = y` alone.
7. **Redundant indexes double write cost**: Every INSERT/UPDATE maintains all indexes. Dropping redundant single-column indexes covered by new composites reduces write amplification.
8. **Migration lock_timeout**: Always set `lock_timeout` before `CREATE INDEX` in migrations to prevent production lock storms.
9. **`None` propagation**: When a field has a default of `None` and callers read it without checking, add a None guard at the consumption point. Tests must cover the `None` path explicitly.
