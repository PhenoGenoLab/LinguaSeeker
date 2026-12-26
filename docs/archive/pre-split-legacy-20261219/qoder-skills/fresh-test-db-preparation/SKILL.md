---
name: fresh-test-db-preparation
description: Clone production/dev database and clean evidence tables while preserving terminology for fresh evaluation runs
source: auto-skill
extracted_at: '2026-06-11T14:29:13.766Z'
---

# Fresh Test Database Preparation

When running end-to-end evaluations or testing pipeline changes, you often need a clean database state while preserving the expensive-to-rebuild terminology reference data (4M+ entries, 10M+ aliases).

## When to Use

- Running fresh end-to-end evaluation benchmarks
- Testing pipeline changes that affect evidence persistence
- Debugging Phase 3 standardization with clean evidence state
- Creating isolated test databases from production/dev data

## Procedure

### Step 1: Identify Source Database

Check current database configuration:

```bash
grep "db:" backend/config/environments/development.yaml
# Output: db: "lingua_dev"
```

Verify source database has terminology data:

```bash
PGPASSWORD="<password>" psql -h 127.0.0.1 -U <user> -d <source_db> -c "
SELECT source_db, count(*) FROM lingua.terminology_entries GROUP BY source_db ORDER BY count DESC;"
```

Expected: HGNC (~45K), OMIM (~27K), HPO (~20K), MONDO (~2K), ClinVar (~4M)

### Step 2: Clone Database

**Critical**: Disconnect all sessions from source database before cloning:

```bash
# 1. Terminate all connections to source DB
sudo -u postgres psql -c "
SELECT pg_terminate_backend(pid) 
FROM pg_stat_activity 
WHERE datname = '<source_db>' AND pid <> pg_backend_pid();"

# 2. Clone with template (must be done in separate command)
sudo -u postgres psql -c "
CREATE DATABASE <target_db> WITH TEMPLATE <source_db> OWNER <user>;"
```

**Why separate commands**: PostgreSQL cannot run `CREATE DATABASE` inside a transaction block, and `pg_terminate_backend()` + `CREATE DATABASE` together trigger transaction mode.

### Step 3: Clean Evidence Tables (Preserve Terminology)

Truncate all evidence/pipeline tables while keeping terminology reference data intact:

```sql
TRUNCATE
  lingua.pipeline_run_states,
  lingua.run_evidence_items,
  lingua.evidence_entity_bindings,
  lingua.normalized_entities,
  lingua.canonical_evidence_items,
  lingua.source_document_identifiers,
  lingua.source_documents,
  lingua.literature_profiles,
  lingua.frontend_search_index,
  lingua.entity_merge_events,
  lingua.review_audit_events,
  lingua.processing_runs,
  lingua.chat_messages,
  lingua.chat_sessions
CASCADE;
```

**Tables preserved** (expensive to rebuild):
- `terminology_entries` (~4.2M rows)
- `terminology_aliases` (~10.9M rows)
- `terminology_relationships` (~4.1M rows)
- `terminology_embeddings` (~94K rows)

**Tables cleared** (pipeline execution data):
- All evidence items, normalized entities, bindings
- Pipeline run states and processing runs
- Source documents and identifiers
- Literature profiles and search index
- Chat/review audit events

### Step 4: Update Configuration

Edit `backend/config/environments/development.yaml`:

```yaml
postgres:
  host: "127.0.0.1"
  db: "<target_db>"  # Changed from source_db
  schema: "lingua"
```

Backend with `--reload` will automatically reconnect to the new database.

### Step 5: Clean Preprocessed Cache (Optional)

If running fresh end-to-end evaluation (not using preprocessed fastpath), remove cached Phase 1+2 outputs:

```bash
rm -rf benchmark/layer3/ground_truth/clingen_*/preprocessed/
```

This forces the evaluation to run the full pipeline instead of loading cached results.

### Step 6: Verify State

```bash
# Check terminology preserved
PGPASSWORD="<password>" psql -h 127.0.0.1 -U <user> -d <target_db> -c "
SELECT 'terminology_entries' as tbl, count(*) FROM lingua.terminology_entries
UNION ALL SELECT 'terminology_aliases', count(*) FROM lingua.terminology_aliases
UNION ALL SELECT 'processing_runs', count(*) FROM lingua.processing_runs
UNION ALL SELECT 'run_evidence_items', count(*) FROM lingua.run_evidence_items;"
```

Expected output:
```
         tbl          |  count   
----------------------+----------
 terminology_entries  |  4224483
 terminology_aliases  | 10892919
 processing_runs      |        0
 run_evidence_items   |        0
```

## Database Naming Convention

Use `<prefix>_dev` suffix for development databases:
- `lingua_db` → `lingua_dev` (development)
- `lingua_prod` → production (if exists)
- `cross_evidence_test` → integration tests

## Time Estimates

| Operation | Duration |
|-----------|----------|
| Clone database (4.2M terminology) | ~30s |
| TRUNCATE evidence tables | ~2s |
| Config reload (backend --reload) | ~3s |
| **Total** | **~35s** |

Compare to rebuilding terminology from scratch:
- Import HGNC/OMIM/HPO/ClinGen/ClinVar: **2-4 hours**
- Build embeddings (requires GPU): **1-2 hours**

## Common Pitfalls

### 1. Cannot Clone: "source database is being accessed by other users"

**Solution**: Terminate all connections first (see Step 2). Even a single idle connection blocks `CREATE DATABASE ... WITH TEMPLATE`.

### 2. Backend Still Connected to Old Database

**Symptom**: After config change, backend queries still hit old database.

**Diagnosis**:
```bash
PGPASSWORD="<password>" psql -h 127.0.0.1 -U <user> -d <target_db> -c "
SELECT count(*) FROM pg_stat_activity WHERE datname = '<target_db>';"
```

**Solution**: Backend with `--reload` auto-reconnects. If not, restart manually:
```bash
# Find backend PID
ps aux | grep "uvicorn app.main" | grep -v grep | awk '{print $2}'

# Restart (or wait for --reload to pick up config change)
kill -HUP <pid>
```

### 3. Preprocessed Cache Causes Stale Results

**Symptom**: Evaluation runs instantly but uses old Phase 2 output.

**Diagnosis**:
```bash
ls benchmark/layer3/ground_truth/clingen_*/preprocessed/phase_2/extraction_result.json
```

**Solution**: Delete preprocessed cache before running evaluation:
```bash
rm -rf benchmark/layer3/ground_truth/clingen_*/preprocessed/
```

### 4. Model Server Not Running (Phase 3 Semantic Matching Fails)

**Symptom**: Phase 3 completes but `entity_standardization_accuracy = 0%`. Backend logs show:
```
Semantic matching service error for candidate ...: All connection attempts failed
```

**Diagnosis**:
```bash
curl -s http://localhost:8001/health
# If connection refused → model server not running
```

**Impact**: Without model server, only precise matching (exact/alias) works. Semantic similarity fallback is unavailable. This is expected for CPU-only environments.

**Solution**: Start model server if GPU available:
```bash
cd backend/services/model-server
uv run python main.py
```

## Example: Fresh Evaluation Run

```bash
# 1. Clone and clean
sudo -u postgres psql -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'lingua_dev' AND pid <> pg_backend_pid();"
sudo -u postgres psql -c "CREATE DATABASE lingua_dev_fresh WITH TEMPLATE lingua_dev OWNER lingua_user;"

# 2. Update config (or use environment variable)
export POSTGRES_DB=lingua_dev_fresh

# 3. Clean preprocessed cache
rm -rf benchmark/layer3/ground_truth/clingen_*/preprocessed/

# 4. Run evaluation
uv run python -m benchmark.layer3.evaluate --entries clingen_000 clingen_001 clingen_002

# 5. Check results
ls -lt benchmark/layer3/reports/eval_*.json | head -1
```

## Key Insights

1. **Terminology is expensive, evidence is cheap**: Rebuilding 4.2M terminology entries takes hours; clearing evidence tables takes seconds. Always preserve terminology when creating fresh test databases.

2. **TRUNCATE CASCADE is safe for evidence tables**: The evidence tables have foreign key dependencies, but `CASCADE` handles them correctly. Terminology tables have no dependencies on evidence tables.

3. **Database cloning requires exclusive access**: PostgreSQL's `CREATE DATABASE ... WITH TEMPLATE` needs the source database to have zero active connections. Use `pg_terminate_backend()` to force disconnect.

4. **Backend auto-reconnects with --reload**: When you change `development.yaml`, uvicorn's file watcher detects the change and restarts the application, which re-reads the config and creates a new connection pool to the new database.

5. **Preprocessed cache bypasses pipeline**: If `ground_truth/<entry>/preprocessed/phase_2/extraction_result.json` exists, evaluation loads it directly instead of running the pipeline. Delete this cache to force fresh pipeline execution.

6. **Model server is optional for Phase 3**: Precise matching (exact/alias lookup) works without model server. Semantic similarity (embedding + rerank) requires model server on port 8001 with GPU. For benchmark evaluation, expect lower standardization accuracy without model server.
