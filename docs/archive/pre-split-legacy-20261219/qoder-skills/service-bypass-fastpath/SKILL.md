---
name: service-bypass-fastpath
description: Add API-level bypass for slow/unreliable services when pre-computed alternatives exist
source: auto-skill
extracted_at: '2026-06-09T03:36:39.758Z'
---

# Service Bypass Fast-Path

When a service (like MinerU PDF parsing) causes timeouts or failures, and you have pre-computed alternatives (like JATS XML→markdown), add an optional API field to bypass the unreliable service entirely.

## When to Use

- A service consistently times out or fails (e.g., MinerU >300s for large PDFs)
- You have equivalent pre-computed data available (e.g., `source.md` from JATS XML)
- The service is not the core value proposition (parsing is infrastructure, not the product)
- Downstream consumers only need the output format, not the service's specific processing

## Implementation Pattern

### 1. Add Optional Field to API Request

```python
class PipelineRunRequest(BaseModel):
    # Existing fields
    content_base64: str | None = None
    
    # New bypass field
    pre_parsed_markdown: str | None = None  # Bypasses MinerU Phase 1
```

Update validation to accept either:
```python
if self.source_type == "local":
    if not self.content_base64 and not self.pre_parsed_markdown:
        raise ValueError("source_type='local' requires content_base64 or pre_parsed_markdown")
```

### 2. Propagate Through State

Add field to orchestration state:
```python
class PipelineGraphState(BaseModel):
    pre_parsed_markdown: str | None = None
```

Pass from API to state:
```python
initial_state = PipelineGraphState(
    ...
    pre_parsed_markdown=body.pre_parsed_markdown,
)
```

### 3. Add Fast-Path in Adapter

Check for bypass field before calling the unreliable service:
```python
async def run(self, state: PipelineGraphState) -> PipelineGraphState:
    if state.pre_parsed_markdown:
        return await self._build_from_pre_parsed(state)
    
    # Normal path through unreliable service
    ...
```

### 4. Construct Compatible Output

The bypass must produce output **identical in structure** to the normal path:
```python
async def _build_from_pre_parsed(self, state):
    # Write markdown
    md_path = output_dir / "output.md"
    async with aiofiles.open(str(md_path), "w") as f:
        await f.write(state.pre_parsed_markdown)
    
    # Construct metadata compatible with downstream consumers
    metadata = {
        "total_pages": 1,
        "pages": [{"page_number": 1, "markdown": state.pre_parsed_markdown, ...}],
        "content_blocks": [],  # Empty if not available
    }
    async with aiofiles.open(str(meta_path), "w") as f:
        await f.write(json.dumps(metadata))
    
    # Return same Phase1Output structure
    state.phase_1_output = Phase1Output(
        pdf_path="",
        md_path=str(md_path),
        metadata_path=str(meta_path),
        ...
    )
```

### 5. Preserve Observability

Add summary metadata to distinguish bypass from normal path:
```python
state.phase_1_status = PhaseStatusDetail(
    status=PhaseStatus.COMPLETED,
    ...
    summary={"source": "pre_parsed_markdown"},  # Distinguish from MinerU
)
```

Log the bypass:
```python
logger.info("Phase 1 completed (pre-parsed): run={}, {} chars", ...)
```

### 6. Update Callers

Modify evaluation/script to use bypass when available:
```python
# Before: convert to PDF, submit via content_base64
pdf_bytes = markdown_to_pdf_bytes(md_text)
submit_and_poll(client, base_url, pdf_bytes, filename)

# After: submit markdown directly
submit_and_poll(
    client, base_url,
    pdf_bytes=None,
    filename=f"{entry_id}.md",
    pre_parsed_markdown=md_text,
)
```

## Key Considerations

### Downstream Compatibility
- **Critical**: Bypass output must match normal path's structure exactly
- Check what Phase 2/3 actually consume (e.g., `metadata.json` with `pages` and `content_blocks`)
- Missing optional fields (like `content_blocks`) should be empty lists, not absent

### Trade-offs
- **Pro**: Instant completion (0.8ms vs 300s+ timeout)
- **Pro**: Eliminates failure mode entirely
- **Con**: Bypasses service-specific enhancements (OCR, table extraction, figures)
- **Con**: Two code paths to maintain

### When NOT to Use
- Service provides unique value that alternatives cannot match
- No equivalent pre-computed data available
- Bypass would violate data provenance requirements
- Service failures are rare and acceptable

## Real Example: MinerU Timeout Fallback

**Problem**: MinerU PDF parsing timed out (300s × 2 retries) for large articles, causing pipeline failures.

**Solution**: Added `pre_parsed_markdown` field to accept JATS XML→markdown directly:
- Phase 1 completed in 0.8ms (vs 300s+ timeout)
- Constructed compatible `metadata.json` with single page
- Empty `content_blocks` (acceptable for evaluation use case)
- Preserved observability via `summary.source` field

**Result**: Previously failed entries now complete through Phase 1 instantly.

### Pitfall: Validate Pre-Computed Data Quality

When bypassing a service with pre-computed alternatives, **the pre-computed data itself may be low quality**. In our case:
- JATS XML→markdown conversion produced heading-only files for ~6/30 entries (body text was empty, only `#` headings remained)
- The bypass worked correctly (Phase 1 < 1ms), but the LLM correctly identified the heading-only content as `not_relevant` — making it look like a pipeline failure when it was actually a data quality issue
- **Always audit pre-computed data before assuming bypass failures are pipeline bugs**:
  ```bash
  for d in ground_truth/*/; do
    lines=$(wc -l < "$d/source.md")
    headings=$(grep -c "^#" "$d/source.md")
    body=$((lines - headings))
    echo "$d | body_lines=$body"
  done
  ```
- Entries with `body_lines < 20` are likely heading-only / reference-list data and should be flagged or excluded

## Fixing Root Cause of Bad Pre-Computed Data

When pre-computed alternatives (like JATS XML→markdown) produce low-quality output, the root cause is often in the **conversion logic**, not the source data:

### Common Converter Pitfalls

1. **Flat iteration misses nested structure**: Using `body.iter("sec")` + `section.findall("p")` only gets direct child paragraphs, missing nested `<sec><sec><p>` structures. Fix: recursive `_extract_body()` with heading depth tracking.

2. **Silent fallback to raw text**: When structured extraction produces <100 chars, falling back to `_extract_text(root)` strips all formatting, producing heading-free walls of text. The output passes size checks but is unusable.

3. **Stale files skip regeneration**: `if path.exists() and size > 500: return True` prevents re-conversion after fixing the converter.

### Fix Pattern

```python
def _extract_body(body, parts, depth=2):
    heading = "#" * depth
    for child in body:
        if child.tag == "sec":
            title = child.find("title")
            if title: parts.append(f"\n{heading} {title.text}\n")
            for p in child.findall("p"):
                parts.append(f"{extract_text(p)}\n")
            _extract_body(child, parts, depth=min(depth+1, 6))  # Recurse
```

Add **quality check** before skipping existing files:
```python
if path.exists() and size > 500 and not force:
    content = path.read_text()
    if "\n## " in content or "\n# " in content:  # Must have headings
        return True
    print("exists but no headings — re-downloading")
```

Add `--force` flag and `--entries` filter for selective regeneration.

### Pitfall: Trace Full Data Flow Through Persistence

When bypassing a service that produces structured blocks (like MinerU's `content_blocks`), **the persistence layer may only save blocks, not the full text**. This causes downstream phases to receive empty input even when Phase 1 has good markdown.

**Symptoms**:
- Phase 1 completes successfully with good markdown
- Phase 2/3 receives empty text or `not_relevant` status
- Looks like extraction failure, but actually a persistence gap

**Root Cause**:
```python
# persistence.py - only saves blocks, not full markdown
original_data = {
    "blocks": [b.to_dict() for b in result.original_blocks],  # Empty when bypassed
}
# Later: extraction reads blocks → empty → "not_relevant"
```

**Fix**:
1. Save full markdown when blocks are empty:
```python
original_data = {
    "blocks": [b.to_dict() for b in result.original_blocks],
}
if not result.original_blocks and result.formatted_original:
    original_data["formatted_text"] = result.formatted_original  # Fallback
```

2. Add fallback in extraction API:
```python
if not formatted_text and data.get("formatted_text"):
    formatted_text = data["formatted_text"]
    page_spans = [PageSpan(span_id=f"{track.value}-p1", page=1, 
                           start_offset=0, end_offset=len(formatted_text))]
```

**Key Lesson**: When bypassing a service, trace the **full data flow** through persistence → extraction → LLM, not just the immediate next phase. Test with a real document end-to-end.

## Verification Checklist

- [ ] API accepts bypass field without errors
- [ ] Fast-path produces output compatible with downstream consumers
- [ ] Observability distinguishes bypass from normal path
- [ ] Callers can opt-in to bypass (not forced)
- [ ] Normal path still works when bypass field is absent
- [ ] Performance improvement is measurable (ms vs minutes)
- [ ] **Pre-computed data quality audited** — check for heading-only or empty-body files before attributing failures to the pipeline
- [ ] **Persistence layer preserves full text** when blocks are empty — test end-to-end with a real document
- [ ] **Standalone MetaData tables exist** — tables like `frontend_search_index` (defined with separate `MetaData()`, not `Base.metadata`) are not auto-created by Alembic; verify they exist before running pipeline end-to-end
