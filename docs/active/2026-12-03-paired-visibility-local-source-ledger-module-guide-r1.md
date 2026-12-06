# Paired-visibility local source ledger

**Status:** in-progress  
**Created:** 2026-12-03

This module builds a supplemental, hash-bound candidate ledger from local JATS
sources. It does not mutate the frozen 100-article manifest and does not admit a
candidate to the confirmatory denominator.

## Quick start

```bash
uv run python scripts/build_paired_visibility_local_source_candidate_ledger_r1.py
uv run pytest -q tests/overall_design/test_paired_visibility_local_source_candidate_ledger_r1.py
```

The output is
`benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_local_source_candidate_ledger_r1.json`.

## Data flow

```text
quality queue + retrieval audit + local XML corpus
          │  parse, language/type/case/genetic/English-layer gates
          ▼
identifier and source-byte deduplication
          ▼
supplemental candidate ledger (SHA-256, pending manual review)
```

`scripts/build_paired_visibility_fact_packets_r1.py` consumes selected ledger
sources for a small fact-review pilot. It records paragraph navigation segments,
not adjudicated atomic facts. `scripts/run_paired_visibility_fact_review_r1.py`
then requires atom-level reviewer fields before marking a model response usable.

## Source gates

- XML body language must match `chi`, `spa`, or `por` metadata.
- Review, editorial, and protocol records are excluded.
- A native body, case signal, genetic signal, and same-record English title,
  abstract, or English translation sub-article are required.
- PMCID, PMID, and DOI keys are deduplicated against the current inventory and
  within the supplemental ledger.
- Every retained source has a SHA-256 digest and a repository-relative path.

These checks are eligibility signals only. Patient/family/cohort deduplication,
atomic fact extraction, dual review, arbitration, and English correspondence
remain pending gates.

## Public functions

| Function | Purpose |
| --- | --- |
| `parse_xml(path, language, candidate_id=None)` | Parse and gate one local JATS source into a typed candidate row. |
| `queue_rows()` | Read the quality queue and retrieval audit for eligible local XML candidates. |
| `repository_rows()` | Scan the local experiment corpus for additional language-matched sources. |
| `deduplicate(rows, excluded)` | Remove identifiers already in inventory and duplicate identifiers in the ledger. |
| `main()` | Write the supplemental JSON ledger and counts by language. |

## Fact-packet pilot

The pilot packet currently contains one Chinese, one Spanish, and one Portuguese
source. Portuguese PMC12978374 is stored as a Portuguese primary article plus a
same-record English `sub-article` (`TRen`); the parser explicitly includes that
layer. Candidate entries use `JATS body/sec[…]/p[…]` locators and carry
`atomic_fact_review_required=true`. They must not be counted as facts until
reviewers split the paragraph into atomic claims and bind each claim to a
patient, family, cohort, and variant.

The current supplemental packet contains 55 newly bound sources and 648
paragraph navigation segments. These are source anchors for the reviewers, not
accepted facts or independent patient units. Six of the 42 are Portuguese
syndromic/case supplements produced by
`scripts/fetch_portuguese_syndromic_case_candidates_r1.py` and bound by
`scripts/bind_portuguese_syndromic_candidates_r1.py` and
`scripts/bind_portuguese_legacy_case_candidates_r2.py`.

The companion deduplication queue covers all 100 source-bound inventory rows. It
extracts author/title/variant-token signals and marks every patient, family, and
cohort link as unresolved until manual review. Shared variant tokens only
prioritize review; they do not establish duplicate patients.

The flattened fact-review queue contains 648 pending items. Each requires
reviewer A, reviewer B, and independent arbitration before contributing to the
95% review-coverage gate.

## Testing

```bash
uv run pytest -q \
  tests/overall_design/test_paired_visibility_local_source_candidate_ledger_r1.py \
  tests/overall_design/test_paired_visibility_fact_packets_r1.py
uv run ruff check \
  scripts/build_paired_visibility_local_source_candidate_ledger_r1.py \
  scripts/build_paired_visibility_fact_packets_r1.py \
  scripts/run_paired_visibility_fact_review_r1.py
```

The tests verify the supplemental status, source hashes, exclusion of review
records, English sub-article extraction, and source locators.

## Limitations

The ledger is deliberately larger than the target sample and includes candidate
records that still need manual article-type and patient-overlap checks. Local
XML availability is not evidence that an English-only retrieval would miss the
article. No primary analysis, p-value, confidence interval, or ACMG
reclassification may be generated from this ledger alone.

The latest Portuguese supplement adds 19 source-bound records in total: six
JATS case/syndrome records and 13 bilingual PDFs from SciELO and Acta Médica
Portuguesa. The PDF set includes NCF1 sibling disease, F2 G20210A, LPL G188E,
CES1 p.Gly143Glu, SOX9, IL12RB1, and chromosomal/genetic syndromes. Source
bytes and English-layer checks are retained; atomic fact review and
patient/cohort deduplication remain pending.

After source binding and quality reconciliation, the pending inventory contains
100 hash-verified sources (Chinese 34, Spanish 33, Portuguese 33). This is still
an inventory state, not the final 100-article analyzable sample: patient/cohort
deduplication and fact-level dual review remain open.

The Portuguese quota gap audit records 33/33 source-bound Portuguese articles,
with no remaining language quota gap. A five-page Europe PMC expansion produced 398 metadata
rows and 100 bounded XML attempts; only 12 XML responses were retrieved and none
was a new qualifying Portuguese genetic case article. Access failures remain
unresolved rather than negative evidence.

The XML-only gate produced one Portuguese-body/English-layer signal, but it was
non-genetic social research; the genetic-case signal count was zero. This keeps
the quota gap explicit without converting retrieval or topic-screen failures
into evidence of absence.
