# Persistence JSON Optimization Implementation Plan

**Status:** completed
**Created:** 2026-05-17
**Completed:** 2026-05-19

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace flat `.md` persistence files with structured JSON files that preserve block-level document structure (titles, paragraphs, images, tables, equations) with bbox coordinates, referencing MinerU's `content_list.json` format.

**Architecture:** Preserve MinerU's raw content_list blocks through the pipeline (ParseResult → FormattedDocument → TranslationResult → Persistence). The existing markdown-based translation pipeline remains unchanged for LLM quality; structured blocks are maintained in parallel for JSON output. The translated JSON maps translation segments back to original block structure.

**Tech Stack:** Python, Pydantic, dataclasses, MinerU content_list.json format

---

## Context

### Current Output
```
<output_dir>/<doc_id>/
    original.md          # flat markdown
    translated.md        # flat markdown
    metadata.json        # document metadata
    original_layout.json # sentence-level drift
    translated_layout.json # segment-level drift
    images/
```

### Target Output
```
<output_dir>/<doc_id>/
    original.json        # structured blocks (replaces original.md)
    translated.json      # structured blocks with translations (replaces translated.md)
    metadata.json        # document metadata (enhanced)
    images/
```

`original_layout.json` and `translated_layout.json` are removed — their drift information is folded into `metadata.json`.

### MinerU content_list.json Format (Reference)
```json
[已省略 28 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：[
```

---

### Task 1: Add ContentBlock Contract

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py`

**Step 1: Add ContentBlock dataclass**

Add after the existing `SentenceRegion` class:

```python
[已省略 127 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@dataclass
```

**Step 2: Add `original_blocks` to FormattedDocument**

```python
@dataclass
class FormattedDocument:
    # ... existing fields ...
    original_blocks: List[ContentBlock] = field(default_factory=list)
```

**Step 3: Add `translated_blocks` to TranslationResult**

```python
@dataclass
class TranslationResult:
    # ... existing fields ...
    original_blocks: List[ContentBlock] = field(default_factory=list)
    translated_blocks: List[ContentBlock] = field(default_factory=list)
```

**Step 4: Run tests to verify no regressions**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v
```

**Step 5: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py
git commit -m "feat: add ContentBlock contract for structured JSON persistence"
```

---

### Task 2: Preserve MinerU Blocks in Parser

**Files:**
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/contracts.py`
- Modify: `backend/src/core/ingest_and_digitize_data/parse_document/mineru_parser.py`

**Step 1: Add `content_blocks` field to ParseResult**

In `parse_document/contracts.py`, add to `ParseResult`:

```python
class ParseResult(BaseModel):
    # ... existing fields ...
    content_blocks: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Raw MinerU content_list blocks for structured persistence",
    )
```

**Step 2: Store raw content_list blocks in `_parse_content_list_json`**

In `mineru_parser.py`, modify `_parse_content_list_json` to preserve the raw blocks:

```python
def _parse_content_list_json(self, content_list: list[dict], full_markdown: str) -> _MinerURawResult:
    # ... existing code ...
    # Add raw_blocks to the return
    result["raw_blocks"] = [b for b in content_list if b.get("type") != "discarded"]
    return result
```

And update `_MinerURawResult` to include `raw_blocks`:

```python
class _MinerURawResult(TypedDict):
    state: str
    total_pages: int
    title: str | None
    authors: list[str]
    abstract: str | None
    pages: list[_MinerUPageData]
    full_markdown: str
    images: dict[str, bytes]
    raw_blocks: list[dict]  # NEW
```

Update all return sites in `_parse_extracted_content` to include `raw_blocks: []`.

**Step 3: Pass raw_blocks through _build_result**

```python
def _build_result(self, data: _MinerURawResult) -> ParseResult:
    # ... existing code ...
    return ParseResult(
        # ... existing fields ...
        content_blocks=data.get("raw_blocks", []),
    )
```

**Step 4: Run tests**

```bash
cd backend && uv run pytest tests/core/ingest_and_digitize_data/ -v
```

**Step 5: Commit**

```bash
git add backend/src/core/ingest_and_digitize_data/parse_document/contracts.py
git add backend/src/core/ingest_and_digitize_data/parse_document/mineru_parser.py
git commit -m "feat: preserve MinerU content_list blocks in ParseResult"
```

---

### Task 3: Thread Blocks Through Formatter

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/format/formatter.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/workflow.py`

**Step 1: Pass blocks through formatter**

In `formatter.py`, update `_format_markdown` to accept and forward blocks:

```python
def _format_markdown(
    pages: List[Dict[str, Any]],
    raw_markdown: str = "",
    content_blocks: List[Dict[str, Any]] | None = None,
) -> FormattedDocument:
    # ... existing code ...
    from ...contracts import ContentBlock
    blocks = [ContentBlock.from_mineru_block(b) for b in (content_blocks or [])]

    return FormattedDocument(
        formatted_markdown=formatted,
        sentences=sentences,
        metadata={"page_count": len(pages)},
        raw_markdown=raw_copy,
        original_blocks=blocks,
    )
```

Update `MarkdownFormatter.format` signature similarly.

**Step 2: Pass blocks from workflow to formatter**

In `workflow.py`, the `format_node` function receives `PipelineState`. Update it to pass `content_blocks` from the state's pages or a dedicated field.

The simplest approach: add `content_blocks` to `PipelineState`:

```python
class PipelineState(BaseModel):
    # ... existing fields ...
    content_blocks: List[Dict[str, Any]] = Field(default_factory=list)
```

In the workflow's entry point, populate `content_blocks` from `ParseResult.content_blocks`.

**Step 3: Run tests**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v
```

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/format/formatter.py
git add backend/src/core/cross_lingual_process_and_extract_evidence/workflow.py
git add backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py
git commit -m "feat: thread MinerU blocks through formatter into FormattedDocument"
```

---

### Task 4: Produce Translated Blocks in Translator

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py`

**Step 1: After translation, map translated text back to blocks**

In `MultiStageTranslator.run_pipeline()`, after joining translated segments into `final_translated`, produce `translated_blocks`:

```python
[已省略 39 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _build_translated_blocks(
```

The key helper `find_translated_text_for_block` uses the segment source_text to find which segments cover this block, then returns the concatenated translated_text of those segments.

**Step 2: Set translated_blocks on TranslationResult**

In `run_pipeline`, after building `TranslationResult`, add:

```python
translated_blocks = _build_translated_blocks(
    formatted.original_blocks, final_translated, result.segments,
)
result = TranslationResult(
    # ... existing fields ...
    original_blocks=formatted.original_blocks,
    translated_blocks=translated_blocks,
)
```

**Step 3: Run tests**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v
```

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py
git commit -m "feat: produce translated blocks by mapping translation back to block structure"
```

---

### Task 5: Rewrite Persistence to Save Structured JSON

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/persistence.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py`

**Step 1: Update SavedDocuments contract**

```python
@dataclass
class SavedDocuments:
    """Result of persisting cross-lingual documents to storage."""

    original_json_path: Path       # was original_md_path
    translated_json_path: Path     # was translated_md_path
    metadata_path: Path
    image_dir: Path
    image_paths: list[Path]
    output_dir: Path
    created_at: datetime
```

Update `CrossLingualOutput` similarly — replace `original_md_path`/`translated_md_path` with `original_json_path`/`translated_json_path`.

**Step 2: Rewrite `save()` method**

Replace markdown file writes with JSON:

```python
[已省略 62 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def save(self, result, output_dir, doc_id, image_paths=None, raw_markdown=""):
```

**Step 3: Remove `_save_original_layout` and `_save_translated_layout` methods**

These are no longer needed — drift info is folded into metadata.json.

**Step 4: Update `to_output()` to use new path names**

```python
@staticmethod
def to_output(result, saved):
    return CrossLingualOutput(
        # ... other fields ...
        original_json_path=str(saved.original_json_path),
        translated_json_path=str(saved.translated_json_path),
    )
```

**Step 5: Run tests**

```bash
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v
```

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/persistence.py
git add backend/src/core/cross_lingual_process_and_extract_evidence/contracts.py
git commit -m "feat: replace .md persistence with structured JSON (original.json, translated.json)"
```

---

### Task 6: Update E2E Script and Tests

**Files:**
- Modify: `backend/scripts/e2e_full.py`
- Modify: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_integration.py`

**Step 1: Update e2e_full.py**

Pass `content_blocks` from parse result through to the translation pipeline. Update `parse_one` to return `content_blocks`. Update `translate_and_save` to pass them to the service.

**Step 2: Update test assertions**

Replace assertions on `original.md` / `translated.md` existence with assertions on `original.json` / `translated.json`. Verify JSON structure has `blocks` array with proper `type`/`page_idx` fields.

**Step 3: Run full test suite**

```bash
cd backend && uv run pytest tests/ -v
```

**Step 4: Run e2e test**

```bash
cd backend && uv run python scripts/e2e_full.py downloads/zh/法布雷病1例.pdf
```

Verify output contains `original.json` and `translated.json` with proper block structure.

**Step 5: Commit**

```bash
git add backend/scripts/e2e_full.py
git add backend/tests/
git commit -m "test: update e2e script and tests for structured JSON persistence"
```

---

### Task 7: Cleanup and Documentation

**Files:**
- Remove: old `original_layout.json` / `translated_layout.json` generation code (already done in Task 5)
- Modify: `progress.txt`
- Modify: `docs/` if needed

**Step 1: Verify no references to removed .md paths**

```bash
cd backend && grep -r "original_md_path\|translated_md_path\|original\.md\|translated\.md" src/ --include="*.py"
```

Update any remaining references.

**Step 2: Update progress.txt**

```
[2026-05-17] Replace .md persistence with structured JSON (original.json, translated.json) [DONE]
```

**Step 3: Commit**

```bash
git add -A
git commit -m "chore: cleanup references to removed .md persistence files"
```

---

## JSON Output Schema

### original.json
```json
[已省略 39 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：{
```

### translated.json
```json
[已省略 33 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：{
```

### metadata.json (enhanced)
```json
{
  "doc_id": "法布雷病1例",
  "source_language": "zh",
  "terminology_map": {},
  "translation_warnings": [],
  "sentence_count": 110,
  "segment_count": 2,
  "original_block_count": 42,
  "translated_block_count": 42,
  "created_at": "2026-05-17T01:59:56Z"
}
```

---

## Risk Mitigation

1. **Translation quality**: The LLM translation pipeline stays unchanged — we still translate the full markdown for quality. Block mapping is a post-processing step.

2. **Block alignment**: If a translated segment doesn't cleanly map to a single block (e.g., a segment spans multiple blocks), the helper function concatenates translations from overlapping segments. This is a best-effort mapping.

3. **Non-text blocks**: Images, tables, equations are copied as-is from original blocks. Captions can be translated in a future enhancement.

4. **Backward compatibility**: `CrossLingualOutput` field names change. Any downstream consumers need updating. Check with `grep -r "original_md_path\|translated_md_path" backend/src/`.
