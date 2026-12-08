# parse_document Integration Test Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Status:** completed
**Created:** 2026-05-11
**Completed:** 2026-05-11
**Goal:** Write a real integration test for the `parse_document` module that parses all 9 PDFs from `backend/downloads/` (excluding `v1.1/`) using both MinerU and PaddleOCR, and saves results organized by language for human inspection.

**Architecture:** A single pytest integration test file that iterates over all PDFs in `backend/downloads/`, calls both parsers via `ParseDocumentService`, and writes results (markdown + metadata) to `backend/tests/output/{lang}/{pdf_stem}/`. Uses `@pytest.mark.integration` for CI skip. Parametrized by (pdf_path, language) pairs.

**Tech Stack:** pytest, pytest-asyncio, loguru, pydantic, rust_io.net, rust_io.files, paddleocr

---

## Scope

| Item | Value |
|------|-------|
| PDFs | 9 files from `backend/downloads/{en,zh,ja,ru}/` |
| Excluded | `v1.1/` (old test data) |
| Parsers | MinerU (primary) + PaddleOCR (fallback) |
| Output | `backend/tests/output/{lang}/{pdf_stem}/{parser}/output.md` + `metadata.json` |
| Marker | `@pytest.mark.integration` |

### PDF Inventory

| Lang | File | Size |
|------|------|------|
| en | `10.3389_fimmu.2025.1655475.pdf` | 2.2M |
| zh | `法布雷病1例.pdf` | 985K |
| zh | `一个15例患病的法布雷病家系分析.pdf` | 1.3M |
| zh | `一例极早发型炎症性肠病患儿的临床及IL10RA基因变异分析.pdf` | 1.8M |
| zh | `GLA基因c.92C_A突变法布雷病家系1例.pdf` | 1.4M |
| ja | `52_26.pdf` | 788K |
| ja | `32_2015-0041.pdf` | 6.3M |
| ja | `33_2017-0026.pdf` | 4.6M |
| ru | `elibrary_53981733_40074746.pdf` | 757K |

---

### Task 1: Create parametrized PDF fixture list

**Files:**
- Modify: `backend/tests/core/ingest_and_digitize_data/parse_document/test_integration.py`

**Step 1: Write the fixture and parametrized test skeleton**

Replace the existing `test_integration.py` with a new version that:
- Defines a `pdf_inventory` fixture returning a list of `(pdf_path, lang)` tuples by scanning `backend/downloads/`
- Excludes `v1.1/`
- Has a parametrized test `test_parse_with_mineru` and `test_parse_with_paddleocr`
- Saves output to `backend/tests/output/{lang}/{pdf_stem}/{parser_name}/`

```python
[已省略 107 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："""Integration tests for parse_document module.
```

**Step 2: Verify the file compiles**

Run: `cd backend && uv run python -c "from tests.core.ingest_and_digitize_data.parse_document.test_integration import PDF_INVENTORY; print(f'{len(PDF_INVENTORY)} PDFs found')"`
Expected: `9 PDFs found`

**Step 3: Commit**

```bash
git add backend/tests/core/ingest_and_digitize_data/parse_document/test_integration.py
git commit -m "test: rewrite parse_document integration test with real PDFs and language-based output"
```

---

### Task 2: Run MinerU tests and verify output

**Step 1: Run MinerU integration tests**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_integration.py::TestParseDocumentReal::test_mineru -v -m integration --tb=short 2>&1 | tee /tmp/mineru_test.log`

Expected: 9 tests run (one per PDF). Some may fail if MinerU API is down or token is invalid.

**Step 2: Inspect output files**

Run: `find backend/tests/output -name "output.md" -exec wc -l {} \;`

Expected: One `output.md` per PDF per parser, each with non-zero line count.

**Step 3: Spot-check a Chinese PDF output**

Run: `head -50 backend/tests/output/zh/*/mineru/output.md | head -80`

Expected: Chinese text rendered as markdown.

**Step 4: Commit if tests passed**

```bash
git add backend/tests/output/
git commit -m "test: add MinerU integration test output for 9 PDFs across 4 languages"
```

---

### Task 3: Run PaddleOCR tests and verify output

**Step 1: Run PaddleOCR integration tests**

Run: `cd backend && uv run pytest tests/core/ingest_and_digitize_data/parse_document/test_integration.py::TestParseDocumentReal::test_paddleocr -v -m integration --tb=short 2>&1 | tee /tmp/paddleocr_test.log`

Expected: 9 tests run. PaddleOCR is local so should not fail due to network.

**Step 2: Inspect output files**

Run: `find backend/tests/output -path "*/paddleocr/output.md" -exec wc -l {} \;`

Expected: One `output.md` per PDF, non-zero lines.

**Step 3: Compare MinerU vs PaddleOCR output quality**

Run: `diff <(wc -l backend/tests/output/en/*/mineru/output.md) <(wc -l backend/tests/output/en/*/paddleocr/output.md)`

Expected: Different line counts — MinerU generally produces richer output (figures, tables).

**Step 4: Commit**

```bash
git add backend/tests/output/
git commit -m "test: add PaddleOCR integration test output for 9 PDFs across 4 languages"
```

---

### Task 4: Add .gitignore for test output

**Step 1: Create `.gitignore` in the output directory**

Write `backend/tests/output/.gitignore`:

```
# Test output files — large, not for version control
*
!.gitignore
```

**Step 2: Commit**

```bash
git add backend/tests/output/.gitignore
git commit -m "chore: gitignore test output directory"
```

---

### Task 5: Update progress and docs

**Step 1: Update progress.txt**

Append: `[2026-05-11] [parse_document integration test with real PDFs by language] [done]`

**Step 2: Commit**

```bash
git add progress.txt
git commit -m "docs: record parse_document integration test progress"
```

---

## Verification Checklist

- [ ] `PDF_INVENTORY` collects exactly 9 PDFs (4 zh, 3 ja, 1 en, 1 ru)
- [ ] MinerU test: all 9 PDFs parse successfully, output saved
- [ ] PaddleOCR test: all 9 PDFs parse successfully, output saved
- [ ] Output structure: `tests/output/{lang}/{pdf_stem}/{parser}/output.md` + `metadata.json`
- [ ] Each `output.md` has non-zero content
- [ ] Each `metadata.json` has valid JSON with `total_pages >= 1`
- [ ] `tests/output/` is gitignored
- [ ] No hardcoded secrets in test code
