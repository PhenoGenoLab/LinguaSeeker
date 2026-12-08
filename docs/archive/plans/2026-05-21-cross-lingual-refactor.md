# Cross-Lingual Module Refactor Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Break the 1640-line `translator.py` god object and 664-line `validator.py` into focused modules — separating LLM client management, prompt templates, validation logic, text normalization, and block operations into independent files.

**Architecture:** The `cross_lingual/translate/` package will be restructured from 5 files to a cleaner separation of concerns: `providers.py` for LLM client lifecycle, `prompts/` sub-package grouped by pipeline stage, `validator/` sub-package for validation + normalization + artifact stripping, and `blocks.py` for block-level operations extracted from the translator. The translator itself becomes a pure orchestration facade.

**Tech Stack:** Python, LangChain (ChatOpenAI), loguru, pytest

---

## Current Problems

| File | Lines | Problem |
|------|-------|---------|
| `translator.py` | 1640 | God object: LLM client, retry logic, terminology parsing, block merging, translation, post-processing, drift computation — all in one class |
| `validator.py` | 664 | Mixed concerns: validation, punctuation normalization, placeholder cleanup, OCR fix, redaction marking, artifact stripping |
| `prompts.py` | 279 | All prompt templates in one flat file (format, terminology, translate, review) |

## Target Structure

```
cross_lingual/translate/
├── __init__.py              # Re-exports public API
├── base.py                  # BaseTranslator ABC (unchanged)
├── language_detector.py     # Language detection (unchanged)
├── providers.py             # NEW: LLM client factory + retry logic
├── blocks.py                # NEW: Block merge/split/marker operations
├── postprocess.py           # NEW: Dedup, quality flagging, language check, block building
├── prompts/                 # NEW sub-package
│   ├── __init__.py          # Re-exports all prompt functions
│   ├── format.py            # get_prescan_prompt, get_format_prompt
│   ├── terminology.py       # get_terminology_prompt, get_system_prompt_generation_prompt
│   └── translate.py         # get_translate_prompt, get_full_document_translate_prompt, get_self_review_prompt
├── validator/               # NEW sub-package
│   ├── __init__.py          # Re-exports all validator functions
│   ├── core.py              # validate_translation_output, validate_segment, validate_image_references_preserved, summarize_validation_error
│   ├── normalize.py         # normalize_cjk_punctuation, normalize_placeholders, normalize_keywords_capitalization, fix_email_placeholder, fix_ocr_truncations, fix_word_boundary_redacted
│   ├── artifacts.py         # strip_prompt_artifacts, strip_inline_artifacts, strip_prompt_echo, strip_source_contamination, _is_terminology_echo
│   └── redacted.py          # mark_redacted_values + its regex patterns
└── translator.py            # Slimmed: orchestration only (~400 lines)
```

---

## Task 1: Extract LLM Client to `providers.py`

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/providers.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_translator.py`

**Step 1: Write the failing test**

```python
# Add to backend/tests/core/cross_lingual_process_and_extract_evidence/test_translator.py

def test_providers_create_llm():
    from src.core.cross_lingual_process_and_extract_evidence.cross_lingual.translate.providers import create_llm
    llm = create_llm(model="test-model", api_key="test-key", base_url="http://localhost:8001/v1", temperature=0.0)
    assert llm is not None


def test_providers_create_json_llm():
    from src.core.cross_lingual_process_and_extract_evidence.cross_lingual.translate.providers import create_json_llm
    llm = create_json_llm(model="test-model", api_key="test-key", base_url="http://localhost:8001/v1", temperature=0.0)
    assert llm is not None
```

**Step 2: Run test to verify it fails**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_translator.py::test_providers_create_llm -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.core.cross_lingual_process_and_extract_evidence.cross_lingual.translate.providers'`

**Step 3: Create `providers.py`**

```python
[已省略 159 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""LLM client factory and retry logic for translation pipeline."""
```

**Step 4: Update `translator.py` to use `providers.py`**

Replace the `__init__` and helper methods in `MultiStageTranslator`:

```python
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：# In translator.py, update imports:
```

**Step 5: Run tests to verify**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_translator.py -v`
Expected: ALL PASS

**Step 6: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/providers.py \
       backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py \
       backend/tests/core/cross_lingual_process_and_extract_evidence/test_translator.py
git commit -m "refactor(translate): extract LLM client factory and retry logic to providers.py"
```

---

## Task 2: Split `prompts.py` into stage-specific files

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts/__init__.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts/format.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts/terminology.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts/translate.py`
- Delete: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_prompts.py`

**Step 1: Create the prompts sub-package**

First, rename old file:
```bash
mv backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts.py \
   backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts_old.py
mkdir backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts
```

**Step 2: Create `prompts/format.py`**

```python
[已省略 62 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Prompt templates for the document formatting/normalization stage."""
```

**Step 3: Create `prompts/terminology.py`**

```python
[已省略 58 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Prompt templates for terminology extraction and system prompt generation."""
```

**Step 4: Create `prompts/translate.py`**

```python
[已省略 139 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Prompt templates for the translation and self-review stages."""
```

**Step 5: Create `prompts/__init__.py`**

```python
"""LLM prompt templates for the translation pipeline.

Re-exports all prompt functions for backward compatibility.
"""
from .format import get_format_prompt, get_prescan_prompt
from .terminology import get_system_prompt_generation_prompt, get_terminology_prompt
from .translate import (
    get_full_document_translate_prompt,
    get_self_review_prompt,
    get_translate_prompt,
)

__all__ = [
    "get_format_prompt",
    "get_full_document_translate_prompt",
    "get_prescan_prompt",
    "get_self_review_prompt",
    "get_system_prompt_generation_prompt",
    "get_terminology_prompt",
    "get_translate_prompt",
]
```

**Step 6: Delete old prompts file and run tests**

```bash
rm backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts_old.py
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_prompts.py -v
```

Expected: ALL PASS — imports still work via `from .prompts import ...` because `__init__.py` re-exports everything.

**Step 7: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts/
git rm backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/prompts_old.py 2>/dev/null; true
git commit -m "refactor(translate): split prompts.py into stage-specific files under prompts/"
```

---

## Task 3: Split `validator.py` into focused modules

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator/__init__.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator/core.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator/normalize.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator/artifacts.py`
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator/redacted.py`
- Delete: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator.py`
- Test: `backend/tests/core/cross_lingual_process_and_extract_evidence/test_validator.py`

**Step 1: Create `validator/redacted.py`**

Contains `mark_redacted_values` and its regex patterns (moved from validator.py lines 588-629).

```python
[已省略 37 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Redacted value detection and marking for OCR-processed documents."""
```

**Step 2: Create `validator/artifacts.py`**

Contains all `strip_*` functions and `_is_terminology_echo` (moved from validator.py lines 193-365).

```python
[已省略 40 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Artifact stripping for LLM translation output."""
```

**Step 3: Create `validator/normalize.py`**

Contains all `normalize_*`, `fix_*` functions (moved from validator.py lines 391-663).

```python
"""Text normalization and OCR artifact repair."""
from __future__ import annotations

import re

from loguru import logger


# [CJK_PUNCT_MAP, CJK_PUNCT_TABLE, normalize_cjk_punctuation from lines 392-423]
# [PLACEHOLDER_PATTERNS, normalize_placeholders from lines 427-466]
# [EMAIL patterns, fix_email_placeholder from lines 469-488]
# [OCR truncation patterns, fix_ocr_truncations from lines 492-525]
# [REDACTED word boundary patterns, fix_word_boundary_redacted from lines 528-577]
# [KEYWORDS_RE, normalize_keywords_capitalization from lines 580-663]
```

**Step 4: Create `validator/core.py`**

Contains `validate_translation_output`, `validate_segment`, `validate_image_references_preserved`, `summarize_validation_error` (moved from validator.py lines 13-56, 154-190, 370-388).

```python
[已省略 38 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Translation quality validation."""
```

**Step 5: Create `validator/__init__.py`**

```python
[已省略 50 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Translation quality validation and post-processing.
```

**Step 6: Delete old validator file and run tests**

```bash
rm backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator.py
cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_validator.py -v
```

Expected: ALL PASS

**Step 7: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator/
git rm backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/validator.py 2>/dev/null; true
git commit -m "refactor(translate): split validator.py into core/normalize/artifacts/redacted modules"
```

---

## Task 4: Extract block operations to `blocks.py`

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/blocks.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py`

**Step 1: Create `blocks.py`**

Extract from `translator.py`: `_BLOCK_SEP`, `_BLOCK_MARKER_RE`, `_is_predominantly_english`, `_SHORT_KW_CJK_RE`, `_is_short_keyword`, `_KW_MERGE_SEP`, `_merge_short_keywords`, `_split_merged_keywords`, `_join_blocks_with_markers`, `_split_by_markers`.

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Block-level merge, split, and marker operations for translation."""
```

**Step 2: Update `translator.py` to import from `blocks.py`**

```python
# Replace class-level references:
from .blocks import (
    _BLOCK_SEP,
    _BLOCK_MARKER_RE,
    is_predominantly_english,
    is_short_keyword,
    merge_short_keywords,
    split_merged_keywords,
    join_blocks_with_markers,
    split_by_markers,
)

# Update _translate_blocks to use module-level functions:
# self._merge_short_keywords(...) → merge_short_keywords(...)
# self._join_blocks_with_markers(...) → join_blocks_with_markers(...)
# etc.
```

**Step 3: Run tests**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/test_translator.py tests/core/cross_lingual_process_and_extract_evidence/test_translator_segmentation.py -v`
Expected: ALL PASS

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/blocks.py \
       backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py
git commit -m "refactor(translate): extract block merge/split/marker operations to blocks.py"
```

---

## Task 5: Extract post-processing to `postprocess.py`

**Files:**
- Create: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/postprocess.py`
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py`

**Step 1: Create `postprocess.py`**

Extract from `translator.py`: `_trim_repetitive_content`, `_check_block_language`, `_deduplicate_bilingual_blocks`, `_flag_quality_issues`, `_build_translated_blocks`, `_fallback_block_text`, `compute_translation_drift`.

```python
[已省略 106 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Post-processing: dedup, quality flagging, language check, block building."""
```

**Step 2: Update `translator.py` to import from `postprocess.py`**

```python
from .postprocess import (
    build_translated_blocks,
    check_block_language,
    compute_translation_drift,
    deduplicate_bilingual_blocks,
    flag_quality_issues,
    trim_repetitive_content,
)

# In run_pipeline():
# self._trim_repetitive_content(translated) → trim_repetitive_content(translated)
# self._check_block_language(...) → check_block_language(...)
# self._deduplicate_bilingual_blocks(...) → deduplicate_bilingual_blocks(...)
# self._flag_quality_issues(...) → flag_quality_issues(...)

# In translate_to_result():
# self._build_translated_blocks(...) → build_translated_blocks(...)
# MultiStageTranslator.compute_translation_drift(...) → compute_translation_drift(...)
```

**Step 3: Run full test suite**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v`
Expected: ALL PASS

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/postprocess.py \
       backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py
git commit -m "refactor(translate): extract post-processing (dedup, quality, block building) to postprocess.py"
```

---

## Task 6: Clean up `translator.py` — final slim version

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py`

**Step 1: Verify translator.py is now slim**

After Tasks 1-5, `translator.py` should contain only:
- `TranslationError` exception
- `MultiStageTranslator` class with:
  - `__init__` (uses `providers.py`)
  - `_generate_system_prompt` (uses `prompts/`)
  - `extract_terminology` (uses `providers.py`)
  - `_extract_terminology_json_pairs` (uses `providers.py`)
  - `_parse_terminology` (static, stays — terminology parsing is translator-specific)
  - `_clean_terminology` (static, stays)
  - `_translate_blocks` (orchestrates blocks.py + providers.py)
  - `translate_segments` (orchestrates)
  - `_translate_one_segment` (orchestrates)
  - `_self_review` (orchestrates)
  - `_translate_auxiliary_blocks` (orchestrates)
  - `run_pipeline` (main entry)
  - `translate_to_result` (main entry)

Target: ~500-600 lines (down from 1640).

**Step 2: Verify all tests pass**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v`
Expected: ALL PASS

**Step 3: Run ruff check**

Run: `cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/`
Expected: No errors

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/translator.py
git commit -m "refactor(translate): slim translator.py to pure orchestration (~500 lines)"
```

---

## Task 7: Update `__init__.py` and run full regression

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/__init__.py`

**Step 1: Update `__init__.py` with new module exports**

```python
"""Translation pipeline: language detection, multi-stage LLM translation, validation."""
from .blocks import (
    _BLOCK_SEP,
    is_short_keyword,
    merge_short_keywords,
    split_merged_keywords,
)
from .language_detector import detect_language, should_skip_translation
from .postprocess import (
    build_translated_blocks,
    compute_translation_drift,
    deduplicate_bilingual_blocks,
)
from .providers import create_llm, create_json_llm, invoke_with_retry
from .translator import MultiStageTranslator, TranslationError
from .validator import (
    mark_redacted_values,
    normalize_cjk_punctuation,
    normalize_placeholders,
    strip_prompt_artifacts,
    validate_segment,
    validate_translation_output,
)
```

**Step 2: Run full test suite**

Run: `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v`
Expected: ALL PASS

**Step 3: Run ruff check on entire module**

Run: `cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/`
Expected: No errors

**Step 4: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/translate/__init__.py
git commit -m "refactor(translate): update __init__.py with new module exports"
```

---

## Task 8: Update README.md

**Files:**
- Modify: `backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/README.md`

**Step 1: Update the architecture diagram and module listing**

Update the `translate/` section of the README to reflect the new structure:

```
translate/
├── __init__.py          # Re-exports public API
├── base.py              # BaseTranslator ABC
├── language_detector.py # Language detection via lingua
├── providers.py         # LLM client factory + retry logic
├── blocks.py            # Block merge/split/marker operations
├── postprocess.py       # Dedup, quality flagging, language check, block building
├── prompts/             # Stage-specific prompt templates
│   ├── __init__.py
│   ├── format.py        # Formatting/normalization prompts
│   ├── terminology.py   # Terminology extraction prompts
│   └── translate.py     # Translation + self-review prompts
├── validator/           # Validation and post-processing
│   ├── __init__.py
│   ├── core.py          # Validation functions
│   ├── normalize.py     # Text normalization (punctuation, placeholders, OCR fix)
│   ├── artifacts.py     # Prompt artifact stripping
│   └── redacted.py      # Redacted value marking
└── translator.py        # MultiStageTranslator orchestration (~500 lines)
```

**Step 2: Commit**

```bash
git add backend/src/core/cross_lingual_process_and_extract_evidence/cross_lingual/README.md
git commit -m "docs: update cross_lingual README with new translate/ module structure"
```

---

## Verification Checklist

After all tasks:

1. `cd backend && uv run pytest tests/core/cross_lingual_process_and_extract_evidence/ -v` — ALL PASS
2. `cd backend && uv run ruff check src/core/cross_lingual_process_and_extract_evidence/` — No errors
3. `translator.py` is ~500 lines (down from 1640)
4. `validator.py` is split into 4 focused modules
5. `prompts.py` is split into 3 stage-specific files
6. All external imports still work (backward compatible via `__init__.py` re-exports)
7. `workflow.py`, `persistence.py`, `router.py` — no changes needed (they import from translator/validator which re-export)

## Import Impact Analysis

| Caller | Old import | New import (if needed) |
|--------|-----------|----------------------|
| `workflow.py` | `from .cross_lingual.translate.translator import MultiStageTranslator, TranslationError` | No change |
| `persistence.py` | `from .cross_lingual.translate.translator import MultiStageTranslator` | No change |
| `router.py` | `from .cross_lingual.translate.language_detector import should_skip_translation` | No change |
| `formatter.py` | `from ..translate.prompts import get_format_prompt` | No change (re-exported) |
| All test files | Various imports from translator/validator/prompts | No change (re-exported) |
