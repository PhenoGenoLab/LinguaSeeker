---
name: pipeline-failure-diagnosis
description: Diagnose pipeline execution failures by querying pipeline_run_states JSONB phase status and error messages
source: auto-skill
extracted_at: '2026-06-08T14:47:58.925Z'
---

# Pipeline Failure Diagnosis

When background pipeline evaluations or runs fail without visible output, use this systematic approach to diagnose the root cause by querying the `pipeline_run_states` table.

## When to Use

- Background evaluation tasks (`bg_*`) complete but produce no visible output
- Pipeline runs fail with generic errors
- Need to identify which phase (1/2/3) failed and why
- Investigating infrastructure issues (missing tables, timeouts, file not found)

## Diagnostic Procedure

### Step 1: Check Recent Pipeline Run States

Query the `pipeline_run_states` table to find failed runs from the evaluation timeframe:

```python
stmt = text('''
    SELECT prs.state_json->>'pipeline_status' as status, count(*) as cnt
    FROM pipeline_run_states prs
    WHERE (prs.state_json->'phase_1_status'->>'started_at')::timestamp > 'YYYY-MM-DD HH:MM:SS'::timestamp
    GROUP BY prs.state_json->>'pipeline_status'
    ORDER BY cnt DESC
''')
```

**Expected results**:
- `awaiting_review`: successful runs
- `failed`: failed runs
- `running`: still in progress

### Step 2: Extract Phase-Level Details

For failed runs, extract which phase failed and the error message:

```python
stmt = text('''
    SELECT prs.processing_run_id,
           prs.state_json->>'pipeline_status' as status,
           prs.state_json->'phase_1_status'->>'status' as p1,
           prs.state_json->'phase_1_status'->>'error' as p1_err,
           prs.state_json->'phase_2_status'->>'status' as p2,
           prs.state_json->'phase_2_status'->>'error' as p2_err,
           prs.state_json->'phase_3_status'->>'status' as p3,
           prs.state_json->'phase_3_status'->>'error' as p3_err
    FROM pipeline_run_states prs
    WHERE prs.state_json->>'pipeline_status' = 'failed'
    AND (prs.state_json->'phase_1_status'->>'started_at')::timestamp > 'YYYY-MM-DD HH:MM:SS'::timestamp
''')
```

**Phase status values**: `pending`, `running`, `completed`, `failed`

**Error format**: JSON object with structure:
```json
{
  "attempt": 0,
  "message": "Phase N error description"
}
```

### Step 3: Identify Common Failure Patterns

#### Missing Database Tables or Columns
**Symptom**: `UndefinedTableError: relation "table_name" does not exist` or `UndefinedColumnError: column "table_name.column_name" does not exist`

**Diagnosis — check if migrations are pending**:
```bash
# 1. Check current revision
cd /data/yangzs/Projects/01_ACMG_Lingua/database && \
    ../backend/.venv/bin/python -m alembic -c alembic.ini current

# 2. Check what head should be
../backend/.venv/bin/python -m alembic -c alembic.ini heads

# 3. If current != head, apply pending migrations
../backend/.venv/bin/python -m alembic -c alembic.ini upgrade head
```

**Diagnosis — verify actual columns match model**:
```python
# Check pipeline_run_states columns
async with engine.connect() as conn:
    result = await conn.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='lingua' AND table_name='pipeline_run_states' "
        "ORDER BY ordinal_position"
    ))
    cols = [r[0] for r in result.fetchall()]
    print('Columns:', cols)
```

**Common scenario**: Migration files exist in `database/migrations/versions/` but were never applied (e.g., created in a previous session, server restarted, columns referenced in model but not in DB). The `pipeline_status` column extraction migration (`extract_pipeline_status_20260608`) is a typical example — it adds `pipeline_status` and `last_completed_stage` columns that the ORM model and `recover_orphaned_runs()` query expect.

**Resolution**: Apply pending Alembic migrations:
```bash
cd /data/yangzs/Projects/01_ACMG_Lingua/database && \
    ../backend/.venv/bin/python -m alembic -c alembic.ini upgrade head
```

#### Infrastructure Timeouts
**Symptom**: `Phase N transient error: ... timed out after Xs`

**Common causes**:
- MinerU API timeout (Phase 1)
- LLM API timeout (Phase 2)
- Database connection timeout

**Resolution**: Retry evaluation or investigate infrastructure health

#### File System Errors
**Symptom**: `No such file or directory: '/path/to/file'`

**Diagnosis**: Check if upload path exists and has correct permissions

**Resolution**: Verify file upload workflow or clean up stale references

#### Canonical Evidence Upsert Duplicate Key (Phase 3)
**Symptom**: `UniqueViolationError: duplicate key value violates unique constraint "uq_canonical_evidence_items_identity"`

**Root cause**: In `repositories.py`, `upsert_canonical_evidence()` iterates over `self._run_item_rows` and calls `session.add()` for new canonical items. When multiple run evidence items share the same `(source_document_id, field_id, position_hash, entity_scope_hash)` within a batch, the first `session.add()` creates the row but `existing_lookup` is not updated. The second item with the same identity then also calls `session.add()`, triggering a duplicate key on flush.

**Resolution**: After `session.add(new_item)`, update `existing_lookup` with the new item so subsequent rows with the same identity go through the update path:
```python
existing_lookup[
    (row.source_document_id, row.field_id, row.position_hash, row.entity_scope_hash)
] = new_item
```

**File**: `backend/src/core/standardize_entities_and_align_knowledge/repositories.py`

#### 409 Conflict from Stale In-Memory Dedup
**Symptom**: `HTTP 409 Conflict` when submitting `POST /api/v1/pipeline/run` with a filename that was previously processed

**Root cause**: `PipelineRunner.is_running_for_source()` checks in-memory `_last_states` cache. After server restart or task completion, stale entries remain cached. The runner's `_ACTIVE_STATUSES` filter should exclude terminal states, but if the cache is populated from a previous session, it may still match.

**Resolution**: In evaluation scripts (`benchmark/layer3/evaluate.py`), retry with a unique filename suffix on 409:
```python
if resp.status_code == 409:
    import time as _time
    base, ext = filename.rsplit(".", 1)
    unique_name = f"{base}_{int(_time.time())}.{ext}"
    # retry with unique_name
```

#### Alembic Migration Referencing Non-Existent Table
**Symptom**: `ProgrammingError: relation "frontend_search_index" does not exist` during `alembic upgrade head`

**Root cause**: A migration creates indexes on a table that hasn't been created yet (or was dropped). This is common when migrations are created speculatively.

**Resolution**: Add an existence guard in the migration:
```python
conn = op.get_bind()
result = conn.execute(
    sa.text("SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'TABLE_NAME')")
).scalar()
if result:
    op.create_index(...)
```

**File**: `database/migrations/versions/2026-06-08_add_performance_indexes.py`

#### Uvicorn --reload Blocking During Pipeline Execution
**Symptom**: Editing `app/main.py` or files in `src/` triggers `--reload` but the server hangs during graceful shutdown. Backend stops responding to health checks. The evaluation client times out waiting for pipeline status.

**Root cause**: The uvicorn `--reload` flag triggers graceful shutdown when files change. The lifespan's `runner.shutdown(timeout=90.0)` waits for in-flight pipeline tasks. But the pipeline runs in a `multiprocessing` child process that doesn't receive the shutdown signal, blocking the timeout.

**Diagnosis**:
```bash
# Check if backend is responding
curl -s --max-time 5 http://localhost:8000/health

# Check for stuck child processes
pgrep -P <uvicorn_worker_pid>
ps --ppid <uvicorn_worker_pid> -o pid,stat,args
```

**Resolution**: Kill the stuck child process to unblock the graceful shutdown:
```bash
kill <child_pid>  # the multiprocessing spawn child, not the uvicorn worker
```

After the child dies, uvicorn completes shutdown, reloads, and starts fresh. The orphaned pipeline run is recovered on next startup.

**Prevention**: When running evaluations, avoid editing `app/main.py` or `src/` files that trigger `--reload`. If you must edit, stop the evaluation first.

**Key insight**: `--timeout-graceful-shutdown 120` is not enough when multiprocessing child processes don't cooperate with asyncio cancellation. The child process holds the shutdown hostage until its own work completes or it's killed externally.

#### Standalone MetaData Table Never Created (Phase 3 TRUNCATE)
**Symptom**: `ProgrammingError: relation "frontend_search_index" does not exist [SQL: TRUNCATE TABLE frontend_search_index]`

**Root cause**: The `frontend_search_index` table is defined with standalone `MetaData()` (in `search_index_repo.py`), separate from `Base.metadata`. This means Alembic does NOT autogenerate migrations for it.

**Permanent fix** (preferred — auto-create on every server startup):

In `app/main.py` `lifespan()`, after `wire_dependencies()`:
```python
# Ensure standalone tables (independent MetaData, not managed by Alembic) exist
from src.dao.postgresql.search_index_repo import search_index_metadata
import src.api.wiring as _wiring
_wiring.get_session_factory()  # trigger lazy engine creation
engine = _wiring.get_engine()
if engine is not None:
    async with engine.begin() as conn:
        await conn.run_sync(search_index_metadata.create_all)
```

**Critical gotcha**: `get_engine()` returns `None` if `get_session_factory()` hasn't been called yet — the engine is lazily initialized. Always call `get_session_factory()` first to trigger creation.

**Manual fix** (one-time, for emergencies only):
```python
import asyncio
from src.dao.postgresql.connection import build_async_engine
from src.dao.postgresql.search_index_repo import search_index_metadata

async def create_table():
    engine = build_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(search_index_metadata.create_all)
    await engine.dispose()

asyncio.run(create_table())
```

**Key insight**: Tables defined with standalone `MetaData` (not `Base.metadata`) are invisible to Alembic autogenerate. Always check if a table is on `Base.metadata` or separate metadata before assuming migrations will create it. The lifespan auto-creation pattern is more robust than manual REPL fixes.

**File**: `backend/src/dao/postgresql/search_index_repo.py`

##### Standalone MetaData Table Schema Drift (Missing Column)
**Symptom**: `UndefinedColumnError: column "created_at" of relation "frontend_search_index" does not exist`

**Root cause**: The table definition in `search_index_repo.py` was updated to include new columns (e.g., `created_at`), but `search_index_metadata.create_all()` only creates **missing tables** — it does NOT alter existing tables to add new columns. This is SQLAlchemy's documented behavior: `create_all()` issues `CREATE TABLE IF NOT EXISTS` but never `ALTER TABLE`.

**Diagnosis**:
```python
# Check actual columns vs expected
import asyncio
from sqlalchemy import text
from src.dao.postgresql.connection import build_async_engine

async def check():
    engine = build_async_engine()
    async with engine.connect() as conn:
        result = await conn.execute(text("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name = 'frontend_search_index'
            ORDER BY ordinal_position
        """))
        cols = [r[0] for r in result]
        print('Actual columns:', cols)
    await engine.dispose()

asyncio.run(check())
```

**Resolution**: Manually add the missing column(s):
```python
import asyncio
from sqlalchemy import text
from src.dao.postgresql.connection import build_async_engine

async def add_column():
    engine = build_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("""
            ALTER TABLE frontend_search_index
            ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        """))
    await engine.dispose()

asyncio.run(add_column())
```

**Prevention**: When adding columns to standalone MetaData tables, also add an `ALTER TABLE` migration or startup hook. Options:
1. Add explicit `ALTER TABLE` in lifespan after `create_all()`:
   ```python
   await conn.run_sync(search_index_metadata.create_all)
   # Then add any missing columns
   await conn.execute(text("ALTER TABLE frontend_search_index ADD COLUMN IF NOT EXISTS ..."))
   ```
2. Create an Alembic migration for the column (even though the table isn't managed by Alembic, the migration can still run `ALTER TABLE`)

**Key insight**: `metadata.create_all()` is NOT idempotent for schema changes — it only handles table creation, not column additions. When you add columns to a standalone MetaData table definition, existing databases won't be updated automatically. Always check if the error is "table doesn't exist" vs "column doesn't exist" — they have different fixes.

##### Unreachable Proxy Causing Immediate Connection Failure
**Symptom**: Evaluation returns `error` status with 0/0 fields in <1 second. Backend logs show no pipeline activity. Evaluation output shows `Pipeline error: All connection attempts failed`.

**Root cause**: `evaluate.py`'s `load_proxy()` reads `network.proxy` from `development.yaml` (e.g., `http://127.0.0.1:7890`) and passes it to `httpx.AsyncClient(proxy=...)`. When the proxy process isn't running, httpx fails to connect to the proxy itself — not the target server — causing immediate failure before any API call reaches the backend.

**Diagnosis**:
```bash
# Check if proxy port is listening
ss -tlnp | grep 7890
# If empty → proxy not running
```

**Resolution**: Add a reachability check in `load_proxy()` before returning the proxy URL:
```python
def load_proxy() -> str | None:
    # ... read proxy from config ...
    if proxy:
        import socket
        from urllib.parse import urlparse
        try:
            parsed = urlparse(proxy)
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1.0)
            result = sock.connect_ex((parsed.hostname, parsed.port or 80))
            sock.close()
            if result != 0:
                logger.warning("Proxy {} is not reachable, skipping", proxy)
                return None
        except Exception:
            return None
    return proxy
```

**Key insight**: When `httpx.AsyncClient` is configured with a proxy, ALL requests (including to `localhost:8000`) go through the proxy. If the proxy is down, even local backend API calls fail. The error message "All connection attempts failed" is misleading — it's the proxy connection that failed, not the backend.

**File**: `benchmark/layer3/evaluate.py`

#### LLM API Timeout Cascading to Evaluation Timeout
**Symptom**: Evaluation runs for 25-30 minutes then returns `timeout` status. Backend logs show `catalog_extraction task N/2 failed: Request timed out` followed by retry that also times out.

**Root cause**: Phase 2 `catalog_extraction` sends large document chunks to the LLM API. If the API is slow or overloaded, individual requests can exceed the httpx timeout (default ~15 min). The pipeline retries once (30s backoff), but if the API is still slow, the retry also times out. Total time: ~30 min, exceeding the evaluation's `MAX_POLL_ATTEMPTS * POLL_INTERVAL_S` timeout.

**Diagnosis**:
```bash
# Check for timeout errors in backend logs
grep "Request timed out" logs/YYYY-MM-DD_HHMMSS.log | tail -10
# Check LLM call count progression
grep -c "HTTP Request.*POST.*chat/completions" logs/YYYY-MM-DD_HHMMSS.log
```

**Resolution**: Simply re-run the evaluation. LLM API slowness is typically transient. If persistent, check the LLM provider status or increase timeout configuration.

**Key insight**: The evaluation timeout (default 30 min) is generous for normal runs (~6-12 min) but can be exceeded by a single slow LLM call + retry cycle. The pipeline's retry mechanism (max_retries=2, backoff 30s+60s) adds ~90s overhead before giving up.

#### Phase 3 Skipped: `no_candidates` Despite Non-Empty evidence_items
**Symptom**: Pipeline completes with `awaiting_review` status, but `skip_phase_3_reason = "no_candidates"`. Phase 3 log shows `orig_chains=0, trans_chains=0`. Yet `evidence_items` are non-empty in the Phase 2 output JSON.

**Root cause**: `EvidenceChainBuilder.build()` applies three layers of filtering before creating chains. Items that pass all three layers are grouped into chains; if no items survive, chains are empty and Phase 3 has no candidates to standardize.

**Diagnostic procedure** (check each filter layer in order):

1. **Check source grounding failures** (most common cause):
   ```bash
   grep "ambiguous\|SOURCE_INVALID\|TABLE_UNGROUNDED\|OCR_GAP" logs/<log_file> | grep "<run_id>"
   ```
   - `marking ambiguous` → snippet found multiple times in document → `source_precision = AMBIGUOUS` → filtered by `_is_valid_grounded()`
   - `marking SOURCE_INVALID` → snippet not found in document text
   - This is the #1 cause of empty chains. PMC full-text XML→markdown conversion often produces duplicate paragraphs, causing many snippets to be "ambiguous".

2. **Check role routing discards**:
   ```bash
   grep "Discarding non-primary" logs/<log_file> | grep "<run_id>"
   ```
   - Core fields (`A.gene_symbol`, `B.disease_diagnosis`) routed to `context`/`comparator` role → excluded from chain building

3. **Check target guard contamination**:
   ```bash
   grep "CONTEXT_CONTAMINATION\|target_guard" logs/<log_file> | grep "<run_id>"
   ```
   - Gene symbol doesn't match `extraction_target.gene_symbol` → item marked as contamination

4. **Check chain core field coverage**:
   Even if items pass layers 1-3, each group needs at least one of `A.gene_symbol`, `B.disease_diagnosis`, or `A.variant_hgvs_c/p` with a FOUND value. If all groups have `core_count == 0`, all chains are skipped.

**Key files**:
- `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/core.py`:
  - `EvidenceChainBuilder.build()` (~line 1017) — chain assembly logic
  - `_is_valid_grounded()` (~line 1083) — status + source precision filter
  - `SourceGrounder` (~line 635) — marks snippets as ambiguous/invalid
- `backend/src/core/cross_lingual_process_and_extract_evidence/extract_evidence/stages/role_routing.py` — primary/phenotype/discarded routing

**Key insight**: `evidence_items` in the Phase 2 JSON output are the raw LLM extraction results (before grounding/routing). `evidence_chains` are the post-filter results. A mismatch (items exist, chains=0) means the grounding/routing pipeline filtered everything out. The most common culprit is source grounding marking snippets as "ambiguous" when the source document has repeated text blocks (common with PMC full-text XML→markdown conversion where abstract/introduction/conclusion repeat the same sentences).

**Workaround**: For benchmark entries with known duplicate-text issues, the preprocessed fastpath (`preprocess.py`) can be used to cache whatever Phase 2 produces, then evaluate evidence_items directly (bypassing chain requirement). But this means Phase 3 standardization won't run.

### Dataclass Missing Field in Aggregation
**Symptom**: `AttributeError: 'EntryMetrics' object has no attribute 'moi'`

**Root cause**: `compute_aggregate_metrics()` references `m.moi` but the `EntryMetrics` dataclass doesn't have a `moi` field. This happens when a new aggregation dimension is added without updating the dataclass.

**Resolution**: Add the field to the dataclass with a default value:
```python
@dataclass
class EntryMetrics:
    ...
    moi: str = ""
    ...
```

Also ensure `evaluate_one()` populates the field from the ground truth entry:
```python
metrics = EntryMetrics(
    ...
    moi=entry.get("moi", ""),
)
```

**File**: `benchmark/layer3/evaluate.py`

### Step 4: Correlate with Background Task Output

Background tasks (e.g., `bg_69c3df23`) write to stderr via loguru, so output files may appear empty. Check:

1. Process is still running: `ps aux | grep benchmark.layer3`
2. Backend logs for recent activity: `tail logs/YYYY-MM-DD_HHMMSS.log`
3. Database state (steps 1-2) for actual progress

### Step 5: Verify Fixes

After applying fixes (migrations, config changes), verify:

```bash
# Check backend health
curl -s http://localhost:8000/health

# Verify table exists
uv run --project backend python -c "
import asyncio
from src.dao.postgresql.connection import async_session_factory, build_async_engine
from sqlalchemy import text

async def check():
    engine = build_async_engine()
    sf = async_session_factory(engine)
    async with sf() as session:
        stmt = text(\"SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'TABLE_NAME'\")
        rows = (await session.execute(stmt)).all()
        print('Exists:', bool(rows))
    await engine.dispose()

asyncio.run(check())
"
```

## Key Insights

1. **JSONB phase structure**: Each phase has `status` and `error` fields nested under `phase_N_status`
2. **Timestamp filtering**: Use `phase_1_status->>'started_at'` to filter by evaluation start time
3. **Silent failures**: Background tasks may complete without visible output if logging goes to stderr
4. **Migration dependencies**: Some migrations reference tables that may not exist yet—use existence guards
5. **Retry logic**: Pipeline has built-in retry for transient errors, but persistent failures require investigation
6. **Batch upsert traps**: When adding new items in a loop, always update the lookup dict after `session.add()` to prevent duplicate-key violations on flush
7. **Stale in-memory state**: `PipelineRunner.is_running_for_source()` can block re-submission of the same filename after restart—use unique suffixes or clear cache
8. **Dataclass-aggregation drift**: When adding new aggregation dimensions (by MOI, by entity type), always add the field to the dataclass with a default and populate it in the per-entry function
9. **Loguru stderr**: `evaluate.py` uses `logger.add(sys.stderr)` which means background task output files won't capture log lines—check process status and DB state instead
10. **Pending migrations are silent**: Migration files can exist in `versions/` but never be applied. Always check `alembic current` vs `alembic heads` when encountering `UndefinedColumnError` or `UndefinedTableError` — the migration file may exist but was never run.
11. **Engine lazy initialization**: `get_engine()` returns `None` before `get_session_factory()` is called. In lifespan code, always call `get_session_factory()` first to trigger engine creation before accessing `get_engine()`.
12. **--reload + multiprocessing = deadlock**: Editing `app/main.py` during a running pipeline triggers uvicorn `--reload`, which hangs because the multiprocessing child process blocks graceful shutdown. Kill the child process to unblock.
13. **Standalone MetaData tables need lifespan creation**: Tables on independent `MetaData` (not `Base.metadata`) are invisible to Alembic. Use `metadata.create_all()` in lifespan for automatic creation on every startup.
14. **Proxy down = all requests fail**: When `httpx.AsyncClient` is configured with a proxy, even `localhost` requests route through it. A dead proxy causes "All connection attempts failed" for the entire evaluation in <1s. Always check proxy reachability before use.
15. **LLM timeout cascade**: A single slow LLM API response can cascade: 15min timeout → 30s retry backoff → another 15min timeout → evaluation's 30min poll timeout exceeded. Total wall time ~30min for a transient API issue. Re-run is usually sufficient.
16. **Standalone MetaData schema drift**: `metadata.create_all()` only creates missing tables — it does NOT alter existing tables to add new columns. When you add columns to a standalone MetaData table definition (like `frontend_search_index`), existing databases won't be updated. The error "column X does not exist" requires manual `ALTER TABLE`, not `create_all()`.
17. **Phase 3 no_candidates ≠ Phase 2 failure**: When `skip_phase_3_reason = "no_candidates"`, Phase 2 succeeded (status=completed) and produced evidence_items, but `EvidenceChainBuilder` filtered all items out via three layers: (a) `_is_valid_grounded()` rejects non-FOUND/AMBIGUOUS items, (b) role routing discards non-primary items, (c) groups with zero core fields are skipped. The most common cause is source grounding marking snippets as "ambiguous" due to duplicate text in PMC XML→markdown output. Check `grep "ambiguous\|SOURCE_INVALID" logs/` to confirm.

## Example Diagnostic Flows

### Flow 1: Missing Migration

**Problem**: Background evaluation `bg_abc123` shows no output after 30 minutes

**Investigation**:
1. Query shows 4 failed runs since evaluation start
2. Phase 3 errors: `UndefinedTableError: relation "literature_profiles" does not exist`
3. Check tables: `literature_profiles` missing from database
4. Apply migrations: `alembic upgrade head`
5. Restart evaluation

**Root cause**: Migration creating `literature_profiles` table was not applied

### Flow 2: Multi-Issue Cascade (clingen_005 evaluation)

**Problem**: Evaluation returns `pipeline_status: failed`, 0/0 fields matched

**Investigation**:
1. Check evaluation report JSON → `pipeline_status: "failed"`, `evidence_count: 0`
2. Search backend logs for the run ID → find Phase 3 error:
   - `UndefinedTableError: relation "frontend_search_index" does not exist`
   - `UndefinedColumnError: column pipeline_run_states.pipeline_status does not exist`
3. Also found: `Semantic matching service error: All connection attempts failed` (model server not running)
4. Fix chain:
   - Apply pending Alembic migrations (`alembic upgrade head`) → adds `pipeline_status` column
   - Add `search_index_metadata.create_all()` to `app/main.py` lifespan → auto-creates table on startup
   - Note: model server requires GPU, gracefully degrades when unavailable
5. Restart server and re-run evaluation

**Root cause**: Three independent issues — (a) unapplied migration for extracted columns, (b) standalone MetaData table never created at startup, (c) model server not running (non-blocking). The first two caused Phase 3 to crash; the third caused semantic matching warnings but didn't block completion.

**Key lesson**: When a pipeline fails, check ALL error messages, not just the first one. Multiple independent infrastructure issues can mask each other — fixing one reveals the next.

### Flow 3: Phase 3 Skipped with no_candidates (clingen_000)

**Problem**: Evaluation shows `std=0%`, `tc=-`. Backend logs show `Phase 3 completed but no candidates`. Pipeline status is `awaiting_review` (not failed).

**Investigation**:
1. Check pipeline state: `skip_phase_3_reason = "no_candidates"`
2. Check Phase 2 output: `evidence_items` has 13 items (original) + 12 items (translated), but `evidence_chains = 0`
3. Check source grounding logs: `grep "ambiguous" logs/` shows many snippets "found 2 times, marking ambiguous"
4. Root cause: PMC full-text XML→markdown conversion produces duplicate paragraphs (abstract repeated in introduction, conclusion repeats findings)
5. `_is_valid_grounded()` filters out all items with `source_precision = AMBIGUOUS`
6. No items survive → no chains → Phase 3 has no candidates

**Root cause**: Source document has extensive text duplication from PMC XML structure. Source grounding correctly identifies snippets as appearing multiple times, but this causes ALL items to be filtered out.

**Impact**: Phase 3 standardization cannot run. Evaluation still compares evidence_items (Phase 2 extraction quality) but entity standardization accuracy is 0% because no entities were bound.

**Key lesson**: `evidence_items` and `evidence_chains` are different things. Items are raw LLM output; chains are post-filtered, grounded, grouped results. A pipeline can "succeed" (status=completed) with items but produce zero chains. Always check `evidence_chains` count, not just `evidence_items` count, when diagnosing Phase 3 issues.
