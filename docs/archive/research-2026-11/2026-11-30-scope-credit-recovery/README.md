# Scope Review Credit-Recovery Manifest

**Status:** in-progress  
**Created:** 2026-11-30  
**Completed:** —  
**PR:** —

> Builds a source-free, hash-bound manifest of reviewer calls that failed during the frozen holdout scope screen. It makes no provider calls and does not authorize a retry.

## Quick Start

From the repository root:

```bash
uv run python scripts/build_holdout_scope_credit_recovery_manifest_r1.py
```

The command writes `benchmark/experiments/acmg_multilingual/overall_design/executions/confirmatory_holdout_r2_20261128_r1/scope_review_credit_recovery_20261130_r1/manifest.json`. It refuses to overwrite an existing manifest.

After the exact frozen routes pass a no-content preflight and the separate one-retry authorization is frozen, replay the empty failed reviewer calls with:

```bash
uv run python scripts/replay_holdout_scope_credit_failures_r1.py --workers 4
uv run python scripts/audit_holdout_scope_credit_recovery_r1.py
uv run python scripts/reconcile_holdout_scope_credit_recovery_r1.py --prefix 8660
```

The replay runner writes attempt-2 receipts separately from the original failures. The audit checks every reviewer prompt/receipt and any required GLM arbitration. The overlay reconciles only scope statuses while preserving the selected audited prefix denominator; prefix 8,660 includes the recovery overlay for cards 7,461–7,860. The later 8,261–8,660 cards remain unresolved where provider calls failed. Neither step fetches full text or assigns an evidence score.

## Data Flow

```text
Frozen blind queue + compressed reviewer cards
                  │
                  ├── queue index and review ID alignment
                  ├── prior scope result (must remain unscored)
                  └── reviewer intent/receipt hashes and frozen prompt hash
                                  │
                                  ▼
                  source-free recovery manifest
                  provider calls made = 0
                  retry authorized = false
```

The default interval is zero-based `[7460, 7860)`, corresponding to queue positions 7,461–7,860. Cards with unresolved source metadata are counted separately because they had no reviewer model calls. Each of the remaining cards must have two prior reviewer receipts with the frozen model IDs, matching prompt hashes, return code 1, empty stdout, and an empty-response hash.

## Public API

| Function | Signature | Description |
|---|---|---|
| `build_recovery_manifest` | `build_recovery_manifest(queue_path: Path, cards_path: Path, execution_dir: Path, start_index: int, end_index: int) -> dict[str, Any]` | Validates a queue interval and returns hash-bound prior-call metadata without contacting providers. |
| `retry_role` | `retry_role(card: dict[str, Any], prior_call: dict[str, Any], output_dir: Path, timeout_seconds: int = 180) -> dict[str, Any]` | Replays one audited empty failure at most once, using the same model and prompt while preserving the first receipt. |
| `retry_arbitrator` | `retry_arbitrator(card: dict[str, Any], reviewer_outputs: list[dict[str, Any]], output_dir: Path, timeout_seconds: int = 180) -> dict[str, Any]` | Runs the frozen GLM arbitrator only when both recovered reviewers return valid, disagreeing decisions. |
| `reconcile_status_counts` | `reconcile_status_counts(base_counts: dict[str, int], recovery_counts: dict[str, int], replacement_count: int, replacement_status: str = "unresolved_incomplete_reviews") -> dict[str, int]` | Builds a denominator-preserving status overlay; it does not edit the source queue, original result files, or score ledger. |

The CLI defaults are fixed to the audited credit-failure window. The script checks the latest provider-credit gate before writing output.

The audit entry point is `scripts/audit_holdout_scope_credit_recovery_r1.py`; the reconciliation entry point accepts `--prefix <audited-prefix>`.

## Integrity and Safety Rules

- The manifest contains pseudonymous review IDs and hashes, not article titles, abstracts, or full-text excerpts.
- It rejects mismatched queue/card identities, missing receipts, changed model IDs, changed prompt hashes, successful calls, or nonempty model responses.
- The manifest builder preserves the existing intent and receipt files and makes no calls. The separate replay runner requires a hash-bound one-retry authorization, available credits for the exact models, and writes new attempt records; the original failed receipt remains immutable.
- The recovery audit and prefix overlay do not mutate the candidate ledger, read full text, create evidence scores, or admit candidates to the confirmatory outcome.

## Tests

```bash
uv run pytest -q tests/test_build_holdout_scope_credit_recovery_manifest.py
uv run pytest -q tests/test_replay_holdout_scope_credit_failures.py tests/test_reconcile_holdout_scope_credit_recovery.py
uv run pytest -q tests/test_holdout_scope_review_executor.py
uv run ruff check --no-cache scripts/build_holdout_scope_credit_recovery_manifest_r1.py scripts/replay_holdout_scope_credit_failures_r1.py scripts/audit_holdout_scope_credit_recovery_r1.py scripts/reconcile_holdout_scope_credit_recovery_r1.py tests/test_build_holdout_scope_credit_recovery_manifest.py tests/test_replay_holdout_scope_credit_failures.py tests/test_reconcile_holdout_scope_credit_recovery.py tests/test_holdout_scope_review_executor.py
```

Tests cover exact failed-call selection, metadata-unresolved exclusion, and rejection of prior nonempty responses.
