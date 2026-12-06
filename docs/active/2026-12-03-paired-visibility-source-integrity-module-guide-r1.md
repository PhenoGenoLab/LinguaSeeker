# Paired-visibility source integrity and replacement queues

**Status:** in-progress  
**Created:** 2026-12-03  
**Completed:**  
**PR:** pending

This guide documents the local, no-paid-API tooling used to maintain the
100-article multilingual paired-visibility audit. The tooling verifies source
bytes, builds a buffered quality queue, and performs deterministic Europe PMC
pre-screening. It never promotes a candidate to the confirmatory denominator.

## Data flow

```text
frozen candidate frame (300)
        │
        ├── paired_visibility_100_article_sampling_manifest_r1.json (100)
        │
        ├── paired_visibility_100_article_inventory_r1.json (100)
        │      └── bind_paired_visibility_inventory_sources_r1.py
        │              └── integrity audit (100/100 SHA-256 verified)
        │
        └── build_paired_visibility_quality_queue_r1.py
                └── buffered supplemental queue (2× remaining language target)
                         └── audit_paired_visibility_manifest_r1.py
                                └── metadata/full-text pre-screen only
```

## Scripts

| Script | Purpose | Confirmatory effect |
|---|---|---|
| `scripts/bind_paired_visibility_inventory_sources_r1.py` | Rebind inventory rows to original local HTML/XML/PDF bytes and verify SHA-256 | None |
| `scripts/audit_paired_visibility_inventory_languages_r1.py` | Audit declared/detected language and JATS English-layer signals; binary/text sources remain manual | None |
| `scripts/build_paired_visibility_quality_queue_r1.py` | Rank likely human genetics case/family candidates from the frozen and supplemental provider frames | None; frozen manifest is unchanged |
| `scripts/audit_paired_visibility_manifest_r1.py` | Retrieve/reuse Europe PMC XML, save byte hashes, and classify deterministic pre-screen statuses | None; failures are unresolved |
| `scripts/fetch_portuguese_syndromic_case_candidates_r1.py` | Retrieve a bounded set of Portuguese genetic-syndrome case candidates | None |
| `scripts/bind_portuguese_syndromic_candidates_r1.py` | Append six hash-bound Portuguese candidates with explicit scope/variant status | None |
| `scripts/bind_portuguese_legacy_case_candidates_r2.py` | Append 13 bilingual Portuguese PDF case reports with source hashes and variant-scope labels | None |

## Running the checks

All commands use `uv`:

```bash
uv run ruff check \
  scripts/bind_paired_visibility_inventory_sources_r1.py \
  scripts/audit_paired_visibility_inventory_languages_r1.py \
  scripts/build_paired_visibility_quality_queue_r1.py \
  scripts/audit_paired_visibility_manifest_r1.py

uv run python scripts/bind_paired_visibility_inventory_sources_r1.py
uv run python scripts/audit_paired_visibility_inventory_languages_r1.py
uv run python scripts/fetch_portuguese_syndromic_case_candidates_r1.py
uv run python scripts/bind_portuguese_syndromic_candidates_r1.py
uv run python scripts/build_paired_visibility_quality_queue_r1.py
uv run python scripts/audit_paired_visibility_manifest_r1.py \
  --manifest benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_100_article_quality_queue_r1.json \
  --output-dir benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_100_article_quality_queue_r1_audit \
  --timeout 15 --workers 12 --sleep 0.02
```

The pre-screen writes one XML response per PMCID and a checkpoint file after
each completed row. A network timeout is `retrieval_unresolved`; it is never
converted into an English-negative result.

## Contracts and limitations

- The inventory is source-bound only. A valid hash does not prove article
  eligibility, patient independence, English-layer visibility, or fact-level
  review.
- The quality queue is a replacement pool. Its language counts are deliberately
  larger than the remaining targets so manual review can reject reviews,
  duplicates, and non-genetic records without changing the frozen sample.
- JATS XML can expose a translated title/abstract directly. PDFs, HTML, and
  extracted text require manual language and English-layer checks.
- The pre-screen's genetic/case signals are navigation aids. They are not a
  source-grounded fact extraction and cannot support ACMG criteria.
- Confirmatory admission remains false until exact source locators, normalized
  variants, patient/family linkage, duplicate-cohort review, two independent
  fact reviews, and arbitration are all present.

The current source-bound checkpoint is 100 articles (Chinese 34, Spanish 33,
Portuguese 33), exactly matching the frozen language allocation. The 13 newest
PDF rows are deliberately marked as pending; several have disease-level or
gene-level context without an HGVS locus and can contribute only after the
reviewers verify the final eligibility contract.

## Tests

```bash
uv run pytest -q tests/overall_design/test_paired_visibility_inventory_binding_r1.py \
  tests/overall_design/test_paired_visibility_inventory_language_audit_r1.py \
  tests/overall_design/test_paired_visibility_pre_screen_r1.py \
  tests/overall_design/test_paired_visibility_quality_queue_r1.py
```
