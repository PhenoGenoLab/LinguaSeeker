# Paired Visibility Pre-screen Scripts

**Status:** in-progress  
**Created:** 2026-12-02  
**Completed:** not completed (the 100-article audit remains active)  
**PR:** none

## Purpose

These scripts support retrieval and eligibility pre-screening for the frozen
100-article multilingual visibility audit. They preserve raw source bytes and
make source-language and same-record English-layer checks reproducible. They
do not decide final eligibility, count articles in the primary denominator, or
score evidence.

## Quick start

From the paper repository root:

```bash
uv run ruff check scripts/audit_paired_visibility_manifest_r1.py \
  scripts/build_paired_visibility_replacement_queue_r1.py
uv run python scripts/audit_paired_visibility_manifest_r1.py \
  --timeout 30 --sleep 0.1 --workers 6
uv run python scripts/build_paired_visibility_replacement_queue_r1.py
```

The audit command reads the frozen sampling manifest and writes its result to
`benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_100_article_retrieval_audit_r1/`.
The queue command writes a supplemental, language-stratified candidate ranking
beside the manifest. It never edits the manifest.

## Data flow

```text
Frozen manifest ──> Europe PMC fullTextXML ──> raw PMC XML + SHA-256
                                               │
                                               v
                         language / body / English-layer pre-screen
                                               │
                                               v
                    manual eligibility + patient/cohort dedup + dual review
```

The pre-screen keeps the original XML as the authoritative source and records
the extracted body language, whether an English-visible layer was found, and
coarse genetics/case signals. An automated candidate status means only “send
to manual review.”

## CLI options

`audit_paired_visibility_manifest_r1.py` supports:

| Option | Default | Purpose |
|---|---|---|
| `--manifest` | Frozen R1 sampling manifest | Input manifest path. |
| `--output-dir` | R1 retrieval audit directory | Source XML, checkpoint, and final audit location. |
| `--timeout` | 40 seconds | Per-request timeout. |
| `--sleep` | 0.15 seconds | Small pause while collecting completed rows. |
| `--workers` | 4 | Maximum concurrent Europe PMC requests. |

If interrupted, rerunning reuses already downloaded PMCID XML files. Completed
rows are written incrementally to `audit.partial.json`; the final `audit.json`
is written after all manifest rows have a recorded status.

`build_paired_visibility_replacement_queue_r1.py` has no runtime options. It
reads the frozen candidate frame and current source-bound inventory, filters to
metadata-screened candidates, ranks by language-specific term signals with
identifier tie-breaks, and writes a separate ranking artifact. The ranking is
not a random sample or an eligibility decision.

## Internal functions

The retrieval script's main processing path is `run(manifest_path,
output_dir, timeout, sleep_seconds, workers)`. `parse_record(raw,
expected_language)` parses one JATS XML document; `screen_status(parsed,
error)` maps retrieval and metadata signals into a prescreen status. The queue
script's `score(row)` is a deterministic prioritization heuristic only.

These functions are implementation details; the command-line interface and
generated JSON artifacts are the supported hand-off boundary.

## Status meanings and limits

- `eligible_candidate_pending_manual_review` is not final article admission.
- `retrieval_unresolved` and `parse_unresolved` are unresolved, not negative
  evidence.
- A source hash binds bytes but does not prove correct body language, a valid
  English comparison layer, patient independence, or a supported fact.
- English-character and keyword checks can produce false positives. Human
  review must confirm semantic visibility from the exact English layer.
- Patient/family/cohort overlap still needs a separate linkage decision.
- DOI, PMID, PMCID and publisher identifiers can disagree across provider
  records. Resolve aliases against the publisher page or Crossref metadata
  before counting an article; the DOI string alone is not an independence
  proof.
- The candidate ranking queue is not confirmatory sampling. It cannot alter
  the frozen sample or replace a candidate without the protocol's documented
  replacement disposition.
- Paid model APIs are not used by these scripts.

## Dependencies and validation

The scripts use Python's standard library and the repository's `uv`-managed
Ruff installation. The audit script was run against the 100-row R1 manifest;
its current receipt reports 31 automated manual-review candidates (20 Chinese,
6 Spanish, 5 Portuguese) and 55 retrieval-unresolved rows. Ruff passes for both
scripts. These results are retrieval diagnostics and do not authorize primary
analysis.
