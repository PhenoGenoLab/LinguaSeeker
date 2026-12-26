---
name: ontology-ancestry-evaluation
description: Use ontology hierarchy (is_a relationships) to resolve granularity mismatches in evaluation when LLM extracts specific subtypes vs ground truth umbrella terms
source: auto-skill
extracted_at: '2026-06-09T04:47:00Z'
---

# Ontology Ancestry Matching for Evaluation

When evaluating LLM-based entity extraction, a common failure mode is **clinical semantic granularity mismatch**: the LLM correctly extracts a specific subtype (e.g., "MODY12") while the ground truth uses an umbrella term (e.g., "monogenic diabetes"). Simple string/fuzzy matching fails, but the extraction is clinically correct — the subtype IS-A instance of the umbrella term.

## When to Use

- Evaluating disease/phenotype extraction where ground truth uses broad terms
- LLM extracts more specific terms than expected (not hallucination — over-precision)
- An ontology with hierarchical `is_a` / `subClassOf` relationships exists (MONDO, HPO, SNOMED-CT, ICD)
- Simple string matching produces false negatives for clinically correct extractions

## Architecture

### Data Flow

```
LLM extracts "MODY12"
    ↓
Fuzzy match vs "monogenic diabetes" → FAIL
    ↓
Ontology fallback:
  1. find_id_by_label("MODY12") → MONDO:0012345
  2. get_ancestors(MONDO:0012345) → {MONDO:0015967, MONDO:0005017, ...}
  3. MONDO:0015967 == expected_mondo_id? → YES ✓
```

### Implementation Pattern

#### 1. Build Hierarchy Index from Ontology

Parse OBO Graph JSON format (used by MONDO, HPO, etc.):

```python
class OntologyHierarchy:
    def __init__(self, label_to_id, child_to_parents):
        self._label_to_id = label_to_id      # normalized_label → ONTOLOGY:ID
        self._child_to_parents = child_to_parents  # child_id → {parent_ids}

    @classmethod
    def from_obo_graph_json(cls, json_path):
        data = json.load(open(json_path))
        graph = data["graphs"][0]
        
        # Build label → ID (case-insensitive, normalized)
        label_to_id = {}
        for node in graph["nodes"]:
            label = node.get("lbl", "")
            curie = node.get("id", "")
            if label and curie:
                label_to_id[normalize(label)] = curie_to_id(curie)
        
        # Build is_a adjacency from edges
        child_to_parents = defaultdict(set)
        for edge in graph["edges"]:
            if edge["pred"] == "is_a":
                child = curie_to_id(edge["sub"])
                parent = curie_to_id(edge["obj"])
                if child and parent:
                    child_to_parents[child].add(parent)
        
        return cls(label_to_id, child_to_parents)
```

#### 2. Ancestor Traversal (BFS)

```python
def get_ancestors(self, ontology_id, max_depth=20):
    ancestors = set()
    queue = list(self._child_to_parents.get(ontology_id, set()))
    depth = 0
    while queue and depth < max_depth:
        next_queue = []
        for parent in queue:
            if parent not in ancestors:
                ancestors.add(parent)
                next_queue.extend(self._child_to_parents.get(parent, set()))
        queue = next_queue
        depth += 1
    return ancestors
```

#### 3. Label Lookup with Substring Fallback

```python
def find_id_by_label(self, label):
    norm = normalize(label)
    # Exact normalized match
    if norm in self._label_to_id:
        return self._label_to_id[norm]
    # Substring match for partial labels
    for key, oid in self._label_to_id.items():
        if norm in key or key in norm:
            return oid
    return None
```

#### 4. Integrate into Evaluation

```python
def compare_evidence(expected_fields, extracted_items, 
                     ontology=None, expected_standardization=None):
    expected_id = (expected_standardization or {}).get("disease", "")
    
    for expected in expected_fields:
        # ... normal fuzzy matching ...
        if fuzzy_match(expected_value, extracted_value):
            match_type = "fuzzy"
        
        # Ontology ancestry fallback
        if not matched and ontology and field_id in DISEASE_FIELDS:
            for cand in candidates:
                if ontology.is_label_descendant_of(
                    cand["value"], expected_id
                ):
                    match_type = "ontology_ancestor"
                    matched = True
                    break
```

## Performance Optimization

### Caching

OBO Graph JSON files are large (MONDO: ~150MB+). Build the hierarchy once and cache:

```python
# Save lightweight cache (labels + edges only)
cache = {
    "label_to_id": label_to_id,
    "child_to_parents": {k: sorted(v) for k, v in child_to_parents.items()},
}
json.dump(cache, open("hierarchy_cache.json", "w"))
```

Subsequent loads use cache directly (seconds vs minutes for full parse).

### Label Normalization

```python
def normalize(label):
    text = label.lower().strip()
    text = re.sub(r"\s*\(.*?\)", "", text)  # Remove "(disease)", "(disorder)"
    text = re.sub(r"\s+", " ", text).strip()
    return text
```

## Key Considerations

### When NOT to Use
- Ground truth already uses the same granularity as extraction
- No ontology with hierarchical relationships is available
- The mismatch is a true error (wrong disease entirely), not a granularity issue

### Pitfall: Distinguish Extraction Error from Granularity Mismatch
- **Granularity mismatch**: LLM extracts "MODY12", ground truth is "monogenic diabetes" → clinically correct, ontology confirms IS-A
- **True error**: LLM extracts "type 2 diabetes", ground truth is "monogenic diabetes" → clinically wrong, ontology would NOT confirm ancestry

### Pitfall: CURIE Format Variations
OBO Graph JSON uses full IRIs (`http://purl.obolibrary.org/obo/MONDO_0012345`), not CURIEs (`MONDO:0012345`). Handle both:
```python
def curie_to_id(curie):
    if curie.startswith("http://purl.obolibrary.org/obo/MONDO_"):
        return f"MONDO:{curie.split('MONDO_')[-1]}"
    if curie.startswith("MONDO:"):
        return curie
    return None
```

### Pitfall: Multiple Ontology Sources
Ground truth may use MONDO IDs while LLM extraction uses OMIM or HPO labels. Cross-ontology matching requires additional mapping tables (MONDO↔OMIM xrefs).

## Real Example: ClinGen Evaluation

**Problem**: LLM extracted "maturity-onset diabetes of the young, type 12 (MODY12)" for ABCC8 gene. Ground truth expected "monogenic diabetes" (MONDO:0015967). Fuzzy string match failed.

**Solution**: Loaded MONDO ontology (mondo.json from OBO Foundry), built is_a hierarchy. MODY12 (MONDO:0012345) → ancestors include MONDO:0015967 (monogenic diabetes). Match type: `ontology_ancestor`.

**Result**: B.disease_diagnosis field changed from 0% → 100% match. No prompt changes needed — the extraction was correct, only the evaluation matching was too strict.

## Verification Checklist

- [ ] Ontology file downloaded and parsed successfully
- [ ] Label → ID lookup finds expected entries
- [ ] Ancestor traversal reaches known parent terms
- [ ] Cache file saves/loads correctly
- [ ] Evaluation uses ontology fallback only after string matching fails
- [ ] Match type distinguishes `ontology_ancestor` from `exact`/`fuzzy`
- [ ] Non-ancestor terms still correctly rejected as wrong values
