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
the original six fields.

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
| `numeric.py` | `extract_numeric_facts(text)` | `NumericFact` (field id, UCUM unit, normalised value, span) |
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

**Subject scope.** `SubjectScope.CURRENT_CASE` always carries `patient-1`; unknown
subjects may not carry an identifier *or* a non-unknown scope (`Subject`
validator).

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
2. Add it to `RULE_COVERED_FIELDS` in `contracts.py` if a rule can produce it.
3. Emit `_Hit` records from your rule in `RuleExtractor._rule_hits`.
4. Add a value-shape check in `validation/value_validator.py` when the field is
   not free text, otherwise a rule typo becomes an accepted fact.

Pitfalls: never rewrite the source value (facts must match the frozen text);
never emit a fact whose quote is not a verbatim sentence; keep `span` exact so
`value_span` stays locatable.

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
cd backend
uv run pytest tests/core/tools/fact_chain -q
uv run pytest tests/core/source_fact_chain -q
```

Covered: each rule, registry resolution, skip policy, contract validation of rule
candidates, provider-failure resilience, event grouping, timeline anchoring,
conflict detection, metrics, ontology loaders and the terminology cache.
