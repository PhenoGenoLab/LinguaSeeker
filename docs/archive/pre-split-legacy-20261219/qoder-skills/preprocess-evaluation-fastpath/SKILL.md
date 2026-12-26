---
name: preprocess-evaluation-fastpath
description: Pre-run Phase 1+2 pipeline and cache results to ground_truth for instant evaluation iteration
source: auto-skill
extracted_at: '2026-06-10T10:45:00.000Z'
---

# Preprocess Evaluation Fast-Path

When iterating on evaluation logic (compare_evidence, field matching, etc.), re-running the full pipeline (Phase 1+2+3) for each test is slow (5-15 min per sample). Pre-run Phase 1+2 once, save results to `ground_truth/<entry>/preprocessed/`, then evaluation loads evidence items directly from JSON in <1 second.

## When to Use

- Iterating on evaluation logic (field matching, ontology matching, aggregation)
- Running the same samples multiple times with different evaluation parameters
- Debugging evaluation metrics without changing pipeline behavior
- CI/CD scenarios where pipeline output is stable but evaluation logic changes

## Implementation Pattern

### 1. Create Preprocessing Script

Create `benchmark/layer3/preprocess.py`:

```python
async def preprocess_entry(client, base_url, entry_id):
    """Run Phase 1+2 pipeline and save results to ground_truth."""
    entry_dir = GROUND_TRUTH_DIR / entry_id
    source_path = entry_dir / "source.md"
    md_text = source_path.read_text()
    
    # Submit to pipeline with pre_parsed_markdown
    payload = {
        "source_type": "local",
        "mode": "full",
        "filename": f"{entry_id}.md",
        "pre_parsed_markdown": md_text,
    }
    resp = await client.post(f"{base_url}/api/v1/pipeline/run", json=payload)
    run_id = resp.json()["processing_run_id"]
    
    # Poll until Phase 2 completes (status = awaiting_review means Phase 3 done)
    status_data = await poll_until_terminal(client, base_url, run_id)
    
    if status_data["pipeline_status"] in ("awaiting_review", "completed"):
        # Copy Phase 1+2 outputs to ground_truth
        pipeline_dir = Path("backend/data/pipeline") / run_id
        preprocess_dir = entry_dir / "preprocessed"
        preprocess_dir.mkdir(exist_ok=True)
        
        # Copy phase_1 (output.md, metadata.json)
        shutil.copytree(pipeline_dir / "phase_1", preprocess_dir / "phase_1")
        
        # Copy phase_2 (extraction_result.json)
        shutil.copytree(pipeline_dir / "phase_2", preprocess_dir / "phase_2")
        
        # Save metadata
        meta = {
            "entry_id": entry_id,
            "run_id": run_id,
            "pipeline_status": status_data["pipeline_status"],
            "duration_s": status_data.get("duration_s", 0),
        }
        (preprocess_dir / "preprocess_meta.json").write_text(json.dumps(meta, indent=2))
```

### 2. Modify Evaluation to Use Preprocessed Data

In `benchmark/layer3/evaluate.py`, check for preprocessed data before running pipeline:

```python
async def evaluate_one(entry, sf, client, base_url, semaphore, mondo):
    entry_id = entry["entry_id"]
    metrics = EntryMetrics(entry_id=entry_id)
    
    # Check for preprocessed Phase 1+2 data
    preprocessed_path = GROUND_TRUTH_DIR / entry_id / "preprocessed" / "phase_2" / "extraction_result.json"
    
    if preprocessed_path.exists():
        # Load preprocessed extraction results directly (skip pipeline)
        logger.info("[{}] Using preprocessed Phase 1+2 data", entry_id)
        t0 = time.time()
        
        with open(preprocessed_path) as f:
            extraction_data = json.load(f)
        
        # Extract evidence items from both tracks
        extracted_items = []
        for track_key in ["original_result", "translated_result"]:
            track_data = extraction_data.get(track_key, {})
            for item in track_data.get("evidence_items", []):
                extracted_items.append({
                    "field_id": item.get("field_id", ""),
                    "status": item.get("status", ""),
                    "value": item.get("value", ""),
                    "confidence": float(item.get("confidence", 0) or 0),
                })
        
        metrics.pipeline_status = "preprocessed"
        metrics.evidence_count = len(extracted_items)
        
        # Compare evidence (same as normal path)
        metrics.field_matches = compare_evidence(
            entry.get("expected_evidence", []),
            extracted_items,
            mondo=mondo,
        )
        
        # Track consistency from preprocessed data
        # ... (compute from original vs translated items)
        
        metrics.duration_s = round(time.time() - t0, 2)
        return metrics
    
    # Normal path: submit to pipeline
    # ...
```

### 3. Directory Structure

```
benchmark/layer3/ground_truth/
├── clingen_000/
│   ├── source.md                    # Input markdown
│   ├── expected.json                # Ground truth
│   └── preprocessed/                # Cached pipeline output
│       ├── preprocess_meta.json     # Metadata (run_id, status, duration)
│       ├── phase_1/
│       │   ├── output.md
│       │   └── metadata.json
│       └── phase_2/
│           └── extraction_result.json  # Evidence items
├── clingen_001/
│   └── ...
└── selection.json
```

## Prerequisites

Before running preprocessing, ensure:

1. **Backend server running**:
   ```bash
   # Check if backend is running
   curl -s http://localhost:8000/health || echo "Backend NOT running"

   # Start backend if needed
   cd backend && .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

2. **Dependencies installed**:
   ```bash
   # Install acmg_config_loader if missing
   cd libs/config-loader && uv pip install -e . --python ../../backend/.venv/bin/python
   ```

3. **Port 8000 available**:
   ```bash
   # Kill existing process if port is in use
   lsof -ti:8000 | xargs kill -9 2>/dev/null
   ```

## Usage Workflow

### Initial Preprocessing (one-time per sample)

```bash
# Set PYTHONPATH for imports
export PYTHONPATH=/path/to/project:/path/to/project/backend

# Preprocess 3 samples (takes 5-15 min each)
python -m benchmark.layer3.preprocess --entries clingen_000 clingen_001 clingen_002

# Output:
# 18:38:07 | INFO    | [clingen_000] ✓ Preprocessed (315s)
# 18:43:22 | INFO    | [clingen_001] ✓ Preprocessed (961s)
# 18:58:43 | INFO    | [clingen_002] ✓ Preprocessed (1137s)
```

### Fast Evaluation Iteration

```bash
# Run evaluation (uses preprocessed data, <1s per sample)
python -m benchmark.layer3.evaluate --entries clingen_000 clingen_001 clingen_002

# Output:
# 17:10:24 | INFO    | [clingen_000] Using preprocessed Phase 1+2 data
# 17:10:24 | INFO    | [clingen_000] Preprocessed evaluation complete: 2/3 fields matched
# 17:10:24 | INFO    | [clingen_001] Using preprocessed Phase 1+2 data
# 17:10:24 | INFO    | [clingen_001] Preprocessed evaluation complete: 2/3 fields matched
# 17:10:24 | INFO    | [clingen_002] Using preprocessed Phase 1+2 data
# 17:10:24 | INFO    | [clingen_002] Preprocessed evaluation complete: 3/3 fields matched
# 17:10:24 | INFO    | === Layer 3 Evaluation Complete ===
# 17:10:24 | INFO    |   Entries: 3 | Duration: 0s
# 17:10:24 | INFO    |   Field P/R/F1: 46.7% / 87.5% / 60.9%
```

### Re-Preprocessing After Pipeline Changes

If you modify pipeline code (Phase 1/2 logic), re-run preprocessing:

```bash
# Force re-preprocess (overwrites existing preprocessed/)
python -m benchmark.layer3.preprocess --entries clingen_000 --force
```

## Key Considerations

### When to Use Preprocessed Data

✅ **Use preprocessed when**:
- Iterating on evaluation logic (compare_evidence, field matching)
- Testing different ground truth expectations
- Debugging evaluation metrics
- Running the same samples multiple times

❌ **Don't use preprocessed when**:
- Testing pipeline changes (Phase 1/2/3 logic)
- Validating end-to-end pipeline behavior
- Measuring actual pipeline performance
- Pipeline code has changed since preprocessing

### Stale Data Risk

Preprocessed data becomes stale when:
- Pipeline code changes (extraction prompts, matching logic)
- LLM model changes (different extraction behavior)
- Ground truth source.md changes

**Mitigation**: Include timestamp in `preprocess_meta.json` and warn if older than 7 days:

```python
meta = json.loads((preprocess_dir / "preprocess_meta.json").read_text())
preprocess_time = datetime.fromisoformat(meta["preprocessed_at"])
age_days = (datetime.now() - preprocess_time).days
if age_days > 7:
    logger.warning("[{}] Preprocessed data is {} days old", entry_id, age_days)
```

### Storage Overhead

Each preprocessed entry stores:
- `phase_1/`: ~50-200 KB (markdown + metadata)
- `phase_2/`: ~100-500 KB (extraction_result.json with evidence items)
- Total: ~150-700 KB per entry

For 30 samples: ~5-20 MB (acceptable for git-ignored data)

### Limitations

1. **No Phase 3 data**: Preprocessed path skips standardization, so `entity_standardization_accuracy` is always 0%
2. **Track consistency computed from JSON**: Not from database, may differ slightly from live pipeline
3. **No retry logic**: If preprocessing fails, must manually re-run

## Real Example: clingen_000/001/002 Evaluation

**Before preprocessing**:
- Each evaluation: 5-15 min per sample
- Total for 3 samples: 15-45 min
- Iterating on field matching: painful

**After preprocessing**:
- Preprocessing: 15-20 min (one-time)
- Each evaluation: <1s total
- Iterating on field matching: instant feedback

**Result**: Evaluation iteration cycle reduced from 15-45 min to <1s, enabling rapid development of compare_evidence logic.

## Troubleshooting

### Common Issues

**1. Preprocessing fails with "Backend NOT running"**
```
18:33:14 | ERROR   | [clingen_000] Preprocessing error:
```
**Solution**: Start the backend server first:
```bash
cd backend && .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**2. ModuleNotFoundError: acmg_config_loader**
```
ModuleNotFoundError: No module named 'acmg_config_loader'
```
**Solution**: Install the config loader package:
```bash
cd libs/config-loader && uv pip install -e . --python ../../backend/.venv/bin/python
```

**3. Address already in use (port 8000)**
```
ERROR:    [Errno 98] Address already in use
```
**Solution**: Kill the existing process:
```bash
lsof -ti:8000 | xargs kill -9 2>/dev/null
```

**4. Preprocessing times out after 60 seconds**
```
18:33:14 | ERROR   | [clingen_000] Preprocessing error:
```
**Solution**: Check backend logs for errors. Common causes:
- Backend not responding (check `curl http://localhost:8000/health`)
- Pipeline stuck (check `logs/` for errors)
- LLM API timeout (check network connectivity)

**5. Evaluation shows 0% standardization accuracy**
```
Entity Standardization Accuracy: 0.0%
```
**Expected**: Preprocessed path skips Phase 3 (standardization), so this metric is always 0%. This is by design.

### Debugging Preprocessing Failures

Check backend logs for the specific run:
```bash
# Find latest log file
ls -lt logs/*.log | head -1

# Search for run_id in logs
grep "<run_id>" logs/2026-06-10_*.log | grep -E "Phase|completed|failed|error"
```

## Verification Checklist

- [ ] Preprocessing script runs all 3 phases and saves outputs
- [ ] Evaluation detects `preprocessed/phase_2/extraction_result.json`
- [ ] Evaluation loads evidence items from JSON correctly
- [ ] Field matching works identically to live pipeline path
- [ ] Track consistency computed from preprocessed data
- [ ] `pipeline_status` set to "preprocessed" to distinguish from live runs
- [ ] Re-preprocessing overwrites existing data when `--force` flag used
- [ ] Stale data warning if preprocessed data is >7 days old
