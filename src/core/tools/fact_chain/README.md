# fact_chain (deterministic extraction engine)

> Rule-first medical fact engineering: gene, HGVS, numeric, medication and
> assertion rules run before any model call, and the model only reads the windows
> the rules cannot cover.

## Quick Start

```python
from src.core.shared.tools.fact_chain.contracts import SourceDocument, sha256_text
from src.core.tools.fact_chain.extraction.rule_extractor import RuleExtractor
from src.core.tools.fact_chain.events.event_builder import EventBuilder

text = "Paciente de 48 anos. Variante NM_000352.6:c.4306C>T no gene ABCC8."
document = SourceDocument(document_id="doc-1", text=text, language="pt", source_hash=sha256_text(text))

result = RuleExtractor().extract(document, windows)   # windows from chunk_document()
for candidate in result.candidates:
    print(candidate.field_id, candidate.raw_value, candidate.polarity, candidate.subject_scope)
```

## Architecture

```
SourceDocument ──► chunk_document() ──► DocumentWindow[]
                                            │
                          ┌─────────────────┴──────────────────┐
                          ▼                                    ▼
                  RuleExtractor                        ChainRunner (LLM path)
     gene / hgvs / numeric / medication          only for windows in
     / assertion / subject / temporal            RuleResult.pending_windows
                          │                                    │
                          └────────► merge_candidates ◄────────┘
                                            │
                          candidate_to_fact() (shared contract)
                                            │
                          ┌─────────────────┴─────────────────┐
                          ▼                                   ▼
                    EventBuilder                        ConflictDetector
                  (ClinicalEvent[])                  (SourceConflict[])
                          │
                    TimelineBuilder
                  (anchors + relations)
```

Rules always speak the **v2 field vocabulary**; `resolve_field_id()` maps each
candidate onto the registry the run allows, so a v1 chain still produces exactly
the original six fields. Phase 4 projection then maps source facets to canonical
catalog ids through `FACT_CHAIN_V2_TO_CATALOG_FIELD_ID`. See
[the alignment and rollback guide](../../../../docs/archive/plans/2026-12-14-fact-chain-v2-catalog-alignment.md)
for the full mapping table.

## Public API

### `RuleExtractor`

| Member | Signature | Description |
|---|---|---|
| `extract` | `(document, windows, blocks=None) -> RuleResult` | Run every rule per window and decide which windows need the model |
| `llm_only_fields` | property `-> tuple[str, ...]` | Allowed fields no rule can produce |

`RuleResult` carries `candidates`, `skipped_windows`, `pending_windows` and
`matches_by_rule` counters.

### Rules (`rules/`)

| Module | Entry point | Produces |
|---|---|---|
| `gene.py` | `load_hgnc_index(path)`, `match_gene(text, index)` | `GeneHit` (approved symbol, HGNC id, match type, span) |
| `hgvs.py` | `extract_hgvs_candidates(text)` | `HGVSCandidate` (c., p., transcript, gene, syntax validity, exact token spans) |
| `numeric.py` | `extract_numeric_facts(text, clinical_context=False)` | `NumericFact` (age, duration, lab/function/hemodynamics, UCUM unit, span); v2 enables clinical precision guards |
| `clinical.py` | `extract_clinical_hits(text)` | zygosity, consequence, ACMG classification/criteria and diagnosis hits with exact spans |
| `medication.py` | `extract_medications(text)` | `MedicationHit` (INN name, span) |
| `assertion.py` | `detect_assertion(sentence, span)` | `Assertion` (polarity, certainty) |
| `subject.py` | `assign_subject_scope(sentence, heading, mentions)` | `SubjectScopeAssignment` (scope, subject id, reason) |
| `temporal.py` | `extract_time_expressions(text)` | `TimeMatch` (ISO 8601 absolute / duration / relative) |

### Events (`events/`)

| Type | Purpose |
|---|---|
| `EventBuilder.build(facts)` | Group facts into `ClinicalEvent` nodes by type and time |
| `TimelineBuilder.build(events)` | Anchor relative expressions and emit `EventRelation` edges |

### Validation (`validation/`)

| Function | Contract |
|---|---|
| `validate_candidate_shape(candidate)` | Structural checks before the fact contract |
| `validate_evidence(candidate, document=, window=)` | Quote in source, value in quote, span sanity |
| `validate_value(field_id, raw_value)` | Field-aware value shape (gene, HGVS, numeric) |
| `ConflictDetector.detect(facts, events)` | Intra-document contradictions with claims attached |

### Ontology (`ontology/`)

`load_available_indexes(seed_dir)` loads whatever seeds exist
(`hgnc_complete_set.tsv`, `hp.obo`, `mondo.json`) into `OntologyIndex` objects;
missing files disable one layer and log it. `ucum_lookup` is the single unit table
shared with `rules/numeric.py`.

## Internal Design

**Window coverage.** A window skips the model when it lies wholly inside a
bibliography section, when the registry has no LLM-only fields, or — only with
`short_circuit=True` — when rules cover at least `rule_density_threshold` (0.6) of
its clinical sentences. The default is conservative on purpose: dropping a
phenotype fact to save one call is a product decision, not an optimisation.

**Sentence segmentation.** ASCII terminators split only before whitespace
(`NM_000352.6` and `48.5 mg` stay intact); CJK terminators always split. Every
quote is therefore a real sentence, which is what the verification stage expects.

**Merge precedence.** `merge_candidates()` keeps the rule candidate when a model
candidate reports the same `(field_id, value)`: the rule's span and subject are
deterministic.

**Subject scope.** `SubjectScope.CURRENT_CASE` always carries `patient-1`. In v2,
an unknown patient id may carry `external_case`, `cohort` or
`general_background`; v1 candidate validation preserves the historical
`subject_unknown_with_scope` rejection. Negative/uncertain and non-current scopes
remain in the chain for audit but project as `context_contamination`, not found
Phase 4 evidence.

## Usage Patterns

Rules survive a provider outage:

```python
run = ChainRunner(provider, config, rule_extractor=RuleExtractor()).run(document)
# extract stage may be FAILURE, but gene/variant/age facts are still in run.facts
```

Registry downgrade keeps old data readable:

```python
RuleExtractor(allowed_field_ids=ALLOWED_FIELD_IDS)  # v1: age -> B.age_of_onset
```

## Extension Guide

1. Add the new field id to `FIELD_MODES_V2` in the shared contracts.
2. Add an explicit target in `FACT_CHAIN_V2_TO_CATALOG_FIELD_ID` and, when no
   semantic equivalent exists, an `EvidenceFieldSpec` in the Phase 4 catalog.
3. Add it to `RULE_COVERED_FIELDS` in `contracts.py` if a rule can produce it.
4. Emit `_Hit` records from your rule in `RuleExtractor._rule_hits`.
5. Add a value-shape check in `validation/value_validator.py` when the field is
   not free text, otherwise a rule typo becomes an accepted fact.
6. Add bilingual positive and negation/family counterexamples plus the registry
   alignment test; an unmapped field must make the suite red.

Pitfalls: never rewrite the source value (facts must match the frozen text);
never emit a fact whose quote is not a verbatim sentence; keep `span` exact so
`value_span` stays locatable.

## Schema Contract Registry

`src/core/shared/tools/fact_chain/contracts.py` is the single source for schema
contracts used by the source fact chain:

- stage reply models (`ExtractReply`, `VerifyReply`, `TranslateReply`) and their
  versioned JSON Schema hashes;
- the `v1`/`v2` field registries and presentation modes;
- the pinned GA4GH Phenopacket v2 contract (`PHENOPACKET_SCHEMA_VERSION`,
  `PHENOPACKET_PACKAGE_VERSION`, official descriptor `PHENOPACKET_SCHEMA_SHA256`)
  and every fact-chain field mapping to a validated official field path, ontology
  or enum.

`SCHEMA_CONTRACTS` exposes all entries (`stage:*`, `field_registry:*`,
`phenopacket:v2`). `validate_phenopacket_field_mappings()` validates complete
field coverage, enum values and paths through the official `Phenopacket`
descriptor. `PHENOPACKET_TOP_LEVEL_FIELDS` pins the 10 official top-level fields,
and `validate_phenopacket_payload()` rejects unknown top-level fields, requires
`id`/`metaData` with a v2 schema version, and parses the payload through the
official protobuf schema. Regression tests live in
`tests/core/source_fact_chain/test_schema_registry.py`.

## Performance Notes

Rules are linear regex passes per window; the HGNC index is a dict lookup. The
extractor never touches I/O — loading a seed file is the caller's decision, done
once per service instance.

## Dependencies

| Dependency | Purpose |
|---|---|
| `pydantic` | Shared immutable contracts (`SourceFact`, `Subject`) |
| `loguru` | Seed-loading diagnostics in `ontology/__init__.py` |

No network, no model SDK. The optional `hgvs` package is used for a second syntax
opinion when installed; the built-in grammar keeps the rule offline-capable.

## Testing

```bash
uv run pytest tests/core/tools/fact_chain -q
uv run pytest tests/core/source_fact_chain -q
```

Covered: each rule, registry resolution, skip policy, contract validation of rule
candidates, provider-failure resilience, event grouping, timeline anchoring,
conflict detection, metrics, ontology loaders and the terminology cache.
