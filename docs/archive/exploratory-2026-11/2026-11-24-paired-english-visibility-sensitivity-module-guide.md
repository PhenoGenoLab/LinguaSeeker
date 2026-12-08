# Legacy visibility sensitivity module guide

**Status:** in-progress  
**Created:** 2026-11-24  
**Completed:**  
**PR:** local exploratory artifact

## Purpose

This small analysis module extends the paired English-summary visibility
sensitivity set with source-reviewed Spanish, Portuguese and Chinese articles. It measures
whether a fact supported by the original-language body is explicitly present in
the same article's English abstract. It does not test global English absence,
language-exclusive evidence, or ACMG reclassification.

## Entry points

```bash
uv run ruff check scripts/compute_legacy_expanded_visibility_sensitivity_r2.py \
  scripts/build_legacy_expanded_visibility_report_r2.py
uv run python scripts/compute_legacy_expanded_visibility_sensitivity_r2.py
uv run python scripts/build_legacy_expanded_visibility_report_r2.py
```

`compute_legacy_expanded_visibility_sensitivity_r2.py` reads the prior r1 paired
statistics and five newly adjudicated source packages. It adds only facts with
an original-language support decision and an explicit same-record English
abstract boundary. It writes the pair ledger and exact diagnostics to
`benchmark/experiments/acmg_multilingual/candidate_audits/paired_english_summary_visibility_20261124_r1/legacy_expanded_sensitivity_statistics_r2.json`.

`build_legacy_expanded_visibility_report_r2.py` publishes a short report under
`benchmark/experiments/acmg_multilingual/overall_design/legacy_expanded_visibility_sensitivity_report_r2.json`.

The next audit layer runs:

```bash
uv run python scripts/audit_paired_visibility_eligibility_inventory_r1.py
uv run python scripts/compute_legacy_expanded_visibility_sensitivity_r3.py
uv run python scripts/build_legacy_expanded_visibility_report_r3.py
uv run python scripts/review_additional_paired_visibility_candidates_r2.py
uv run python scripts/compute_legacy_expanded_visibility_sensitivity_r4.py
uv run python scripts/build_legacy_expanded_visibility_report_r4.py
```

The r3 eligibility audit scanned 30 stored candidate-package directories and
found two additional adjudicated same-record-abstract cases not represented in
r2. The r4 review then added five further prior source-reviewed articles and
performed a separate blind, two-model visibility assessment with a third-model
arbitrator. It saved the exact summary text, source/review hashes, prompts and
raw responses; it did not use source-language labels or source quotes in the
visibility prompts. The final r4 report is
`benchmark/experiments/acmg_multilingual/overall_design/legacy_expanded_visibility_sensitivity_report_r4.json`.

## Data flow

```text
r1 paired facts
       +
five frozen source/reviewer/arbitrator packages
       ↓
source-supported fact ledger + same-record English visibility
       ↓
fact McNemar, candidate McNemar, article sign-flip, article sign test
       ↓
exploratory report (confirmatory_admission=false)
```

The new articles are BCL11B (Spanish), TNFAIP3/A20 (Chinese), TUBB3 (Chinese),
KIF1A (Spanish), and BBS2 (Spanish). Each source package is recorded with a
SHA-256 digest for the source packet, both reviewers, the arbitrator, and the
review manifest. Unsupported NMD/de-novo assertions, author-reported ACMG
classifications, and unresolved English correspondence remain in the exclusion
ledger.

## Statistical outputs

The current r4 artifact contains 88 fact rows and 30 article clusters. Among the
27 newly reviewed facts, five were explicitly visible in same-record English
abstracts and 22 were not. The fact-level McNemar p-value is `1.19e-13`, the
article-level sign-flip p-value is `4.48e-5`, and the article sign-test p-value
is `0.000855`; the candidate-level paired endpoint remains `0.02148` as five
articles each have at least one English-visible control fact. All values remain
post-hoc sensitivity diagnostics because candidate articles and facts were not
sampled or frozen before exposure. The report therefore keeps
`statistical_significance_established=false` and does not infer global English
absence or ACMG reclassification.

## Extension rules

Add a new article only when its source packet, two independent reviews,
arbitration output, and same-record English abstract are all present. Add facts
at the smallest defensible unit and exclude facts that are only author claims,
planned follow-up, unresolved identity, or transport failures. Keep the r1
artifact immutable and create a new revision for any extension.

## Verification

The repository's overall-design tests pass with `uv run pytest -q
tests/overall_design`. The r2/r3/r4 builders bind their input artifacts by SHA-256;
the r4 computation also checks that the arbitrator returned exactly the frozen
fact IDs and that no candidate duplicates an article already present in r3.

## Method reference

The evidence-boundary and reproducibility emphasis follows the procedural
guidance in: Kassis, T., Agarwal, V., He, Y., Patel, D., & Brueckner, A. M.
(2026). *Scientific Agent Skills: A Library of Procedural Knowledge for Research
Agents*. arXiv:2609.00065v2. https://doi.org/10.48550/arXiv.2609.00065
