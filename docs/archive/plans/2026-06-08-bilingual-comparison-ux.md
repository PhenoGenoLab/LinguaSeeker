# Bilingual Comparison UX Improvement — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix the poor original/translated evidence comparison UX by (1) making the extracted evidence value the visual anchor, (2) hardening highlight offset logic for cross-lingual text, and (3) replacing the two-card layout with a compact, scan-friendly bilingual view.

**Architecture:** Keep changes inside the existing Phase 4 vertical slice (`core/visualize_evidence_with_expert_in_loop`) and the Evidence frontend module. Backend extends `EvidenceTrackTrace` with `original_value` / `translated_value` fields and tightens `_build_highlight` offset fallback. Frontend replaces the two-column Card layout in `EvidenceDetailView.tsx` with a single comparison panel that leads with the evidence value pair and renders both snippets inside a shared highlight card with a visible value anchor.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest; Next.js App Router, React 18, TypeScript, Tailwind, lucide-react, Vitest + Testing Library for frontend component tests.

**Status:** completed
**Created:** 2026-06-08
**Completed:** 2026-06-08

---

## Problem Statement

The evidence detail page at `/evidence/detail?groupId=...` renders original and translated source spans side-by-side, but the comparison is hard to use:

1. **Highlight offset unreliability.** Stored `start_offset/end_offset` are document-global while `text_snippet` is a short excerpt. `_build_highlight` falls back to substring-searching `value` in `text_snippet`, which:
   - Refuses every value shorter than 3 characters, even when the token is distinctive enough to match safely
   - Cannot locate translated values on the translated track when the value is stored as the original-language string
   - Silently falls back to `(0, 0)` — no visible highlight, no feedback

2. **No visible anchor.** The extracted `value` (the thing the user is reviewing) is not shown in the traceability panel. Users must scan each snippet to rediscover it.

3. **Layout is two disconnected cards.** Original and translated texts sit in separate cards with no visual relationship. There is no way to tell at a glance that both highlight the same evidence entity.

## Success Criteria

1. Every trace panel shows the original-side `value` and the translated-side `value` prominently above the snippets.
2. `_build_highlight` locates a highlight whenever either (a) offsets fit or can be clamped inside the snippet, or (b) an unambiguous case-normalized token match exists. Pure one-letter alphabetic values remain unhighlighted by fallback to avoid false-positive article/nucleotide/amino-acid matches. Offsets never exceed snippet bounds.
3. When highlight offsets are genuinely unknown, the UI displays the full snippet without a mark and a clear "highlight unavailable" indicator rather than an arbitrary highlight.
4. Original and translated snippets share a single comparison panel with aligned visual structure, not two disconnected cards.
5. All existing tests pass; new tests cover the offset fallback improvements and the new `original_value`/`translated_value` contract fields.
6. TypeScript build and ESLint pass.
7. No raw `dict` return annotations are introduced.

---

### Task 1: Backend — Extend `EvidenceTrackTrace` with value anchors

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py`

**Step 1: Write the failing contract test**

Append to `backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py`:

```python
[已省略 26 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_evidence_track_trace_carries_value_anchors():
```

**Step 2: Run to verify failure**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py::test_evidence_track_trace_carries_value_anchors -v`
Expected: FAIL with `__init__() got an unexpected keyword argument 'original_value'`.

**Step 3: Add the two fields to `EvidenceTrackTrace`**

In `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`, replace the existing `EvidenceTrackTrace` definition:

```python
class EvidenceTrackTrace(BaseModel):
    """Original/translated trace pair for one evidence item."""

    canonical_evidence_id: UUID
    field_id: str
    field_name: str | None = None
    original_value: str | None = None
    translated_value: str | None = None
    original: EvidenceChainHighlight | None = None
    translated: EvidenceChainHighlight | None = None
    alignment_confidence: float | None = None
```

**Step 4: Re-run the contract test**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py::test_evidence_track_trace_carries_value_anchors -v`
Expected: PASS.

**Step 5: Wire the values in `search_service.get_group_detail`**

In `backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py`, locate the trace-building block that currently calls `traces.append(EvidenceTrackTrace(...))` and add the two value fields. The `original_value` and `translated_value` variables are already computed a few lines above — just pass them through:

```python
traces.append(
    EvidenceTrackTrace(
        canonical_evidence_id=canonical_id,
        field_id=field_id,
        field_name=str(field_name) if field_name else None,
        original_value=original_value,
        translated_value=translated_value,
        original=original,
        translated=translated,
        alignment_confidence=1.0 if original and translated else None,
    )
)
```

**Step 6: Add a paired-field group-detail test for value anchors**

Do not add `assert traces[0].translated_value is not None` to the existing `test_get_group_detail_pivots_distribution_and_traces` fixture. That fixture currently has `A.gene_symbol` on the original track and `B.disease_diagnosis` on the translated track, so grouping by `field_id` intentionally produces two partial traces.

Append a targeted test to `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py` with matching `field_id` values:

```python
[已省略 62 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

**Step 7: Run all affected tests**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/ -v`
Expected: all PASS.

**Step 8: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py \
        backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py \
        backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py \
        backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py
git commit -m "feat(evidence): expose original_value/translated_value on trace anchors"
```

---

### Task 2: Backend — Harden `_build_highlight` offset fallback

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py`

**Step 1: Write focused highlight fallback tests**

Append to `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py`:

```python
[已省略 42 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def test_build_highlight_value_fallback_is_case_insensitive():
```

**Step 2: Run to verify failure**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py -v -k build_highlight`
Expected: 2 FAIL (`case_insensitive` and `short_distinctive_tokens`). Existing clamping behavior must still pass.

**Step 3: Add bounded value-search helpers**

In `backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py`, add `import re` near the top and add these helpers above `_build_highlight`:

```python
[已省略 37 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：_TOKEN_BOUNDARY = r"A-Za-z0-9_"
```

**Step 4: Rewrite `_build_highlight` while preserving clamping**

Replace the existing `_build_highlight` body with:

```python
[已省略 53 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：def _build_highlight(
```

**Step 5: Keep the ambiguous single-letter regression test**

Rename the existing `test_build_highlight_value_fallback_requires_min_length` to `test_build_highlight_value_fallback_ignores_ambiguous_single_letter_tokens` if you do not add the new test above separately. The important assertion is that `value="A"` in prose still returns `(0, 0)`.

**Step 6: Re-run highlight tests**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py -v -k build_highlight`
Expected: all existing and new `build_highlight` tests PASS, including `test_build_highlight_clamps_invalid_offsets`.

**Step 7: Full test pass**

Run: `cd backend && uv run pytest tests/core/visualize_evidence_with_expert_in_loop/ -v`
Expected: all PASS.

**Step 8: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py \
        backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py
git commit -m "fix(evidence): harden highlight offset fallback for cross-lingual snippets"
```

---

### Task 3: Frontend — Build tested bilingual comparison components

**Files:**
- Modify: `frontend/package.json`
- Modify: `frontend/package-lock.json`
- Create: `frontend/vitest.config.ts`
- Modify: `frontend/src/features/evidence-search/types/evidenceSearch.ts`
- Modify: `frontend/src/features/evidence-search/components/EvidenceDetailView.tsx`
- Modify: `frontend/src/features/evidence-search/components/EvidenceHighlightText.tsx`
- Create: `frontend/src/features/evidence-search/components/BilingualComparison.tsx`
- Create: `frontend/tests/evidence-search/EvidenceHighlightText.test.tsx`
- Create: `frontend/tests/evidence-search/BilingualComparison.test.tsx`

**Step 1: Add the frontend test runner**

Run:

```bash
cd frontend
nvm use
npm install --save-dev vitest @testing-library/react @testing-library/jest-dom jsdom
```

Modify `frontend/package.json` scripts:

```json
{
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "lint": "eslint .",
    "type-check": "tsc --noEmit",
    "test": "vitest run"
  }
}
```

Create `frontend/vitest.config.ts`:

```typescript
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
  },
});
```

**Step 2: Extend the TypeScript trace type**

In `frontend/src/features/evidence-search/types/evidenceSearch.ts`, add two fields to `EvidenceTrackTrace`:

```typescript
export interface EvidenceTrackTrace {
  canonical_evidence_id: string;
  field_id: string;
  field_name?: string | null;
  original_value?: string | null;
  translated_value?: string | null;
  original?: EvidenceChainHighlight | null;
  translated?: EvidenceChainHighlight | null;
  alignment_confidence?: number | null;
}
```

**Step 3: Write failing component tests**

Create `frontend/tests/evidence-search/EvidenceHighlightText.test.tsx`:

```tsx
[已省略 51 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：import "@testing-library/jest-dom/vitest";
```

Create `frontend/tests/evidence-search/BilingualComparison.test.tsx`:

```tsx
[已省略 47 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：import "@testing-library/jest-dom/vitest";
```

**Step 4: Run tests to verify they fail before component changes**

Run: `cd frontend && nvm use && npm run test -- tests/evidence-search/EvidenceHighlightText.test.tsx tests/evidence-search/BilingualComparison.test.tsx`
Expected:
- `BilingualComparison` import fails because the component does not exist.
- `EvidenceHighlightText` test fails because `highlight unavailable` is not rendered.

**Step 5: Update `EvidenceHighlightText` with full null-safe rendering**

Replace `frontend/src/features/evidence-search/components/EvidenceHighlightText.tsx` with:

```tsx
[已省略 55 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："use client";
```

Notes:
- Keep the existing null guard. Partial traces can have `original: null` or `translated: null`.
- Render the unavailable chip whenever `highlight_start === highlight_end`, even when `anchorValue` is absent.
- `anchorValue` stays in the public prop type because callers pass it, but the component does not need to read it for the current chip copy.

**Step 6: Create `BilingualComparison` directly**

Create `frontend/src/features/evidence-search/components/BilingualComparison.tsx`:

```tsx
[已省略 55 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："use client";
```

**Step 7: Use `BilingualComparison` from `EvidenceDetailView`**

In `frontend/src/features/evidence-search/components/EvidenceDetailView.tsx`:

1. Replace `import { EvidenceHighlightText } from "./EvidenceHighlightText";` with:

```tsx
import { BilingualComparison } from "./BilingualComparison";
```

2. Replace the existing traceability body:

```tsx
<div className="grid gap-4 xl:grid-cols-2">
  ...
</div>
```

with:

```tsx
<BilingualComparison trace={selectedTrace} />
```

Keep the existing `Card` header and selected `field_id` display.

**Step 8: Run frontend component tests**

Run: `cd frontend && nvm use && npm run test -- tests/evidence-search/EvidenceHighlightText.test.tsx tests/evidence-search/BilingualComparison.test.tsx`
Expected: all PASS.

**Step 9: Run frontend checks**

Run: `cd frontend && nvm use && npm run type-check && npm run lint`
Expected: both PASS.

**Step 10: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/vitest.config.ts \
        frontend/src/features/evidence-search/types/evidenceSearch.ts \
        frontend/src/features/evidence-search/components/EvidenceDetailView.tsx \
        frontend/src/features/evidence-search/components/EvidenceHighlightText.tsx \
        frontend/src/features/evidence-search/components/BilingualComparison.tsx \
        frontend/tests/evidence-search/EvidenceHighlightText.test.tsx \
        frontend/tests/evidence-search/BilingualComparison.test.tsx
git commit -m "feat(evidence-ui): add tested bilingual comparison panel"
```

---

### Task 4: Integration verification

**Step 1: Backend regression pass**

Run: `cd backend && uv run pytest tests/ -v`
Expected: all PASS.

**Step 2: Frontend regression pass**

Run: `cd frontend && nvm use && npm run test && npm run type-check && npm run lint`
Expected: all PASS.

**Step 3: Frontend build pass**

Run: `cd frontend && nvm use && npm run build`
Expected: clean build, no type or lint warnings.

**Step 4: Manual smoke test**

Start the stack (`docker compose up` or dev servers) and open an evidence detail page that has bilingual traces. Verify:

- The value pair banner shows original + translated values for the selected evidence item.
- When the backend located a highlight, it appears in yellow.
- When the backend could not locate a highlight, a small "highlight unavailable" chip appears and the snippet is shown unmarked.
- Switching between evidence items updates the value banner and both snippets together.

**Step 5: Update progress and lesson logs**

Append to `progress.txt`:

```
[2026-06-08] [Bilingual comparison UX: value anchors + highlight hardening + comparison panel] [Completed]
```

If any debugging detours happened, record them in `lesson.md` per project rules.

**Step 6: Final commit (if any cleanup)**

```bash
git add -A
git commit -m "chore: sync bilingual comparison follow-ups"
```

---

## Out of Scope (future increments)

- **Sentence-level interleaving** — aligning original and translated sentences one-to-one for line-by-line reading. Requires sentence splitting on both tracks and a similarity matcher; defer until real usage shows the value-anchor approach is insufficient.
- **PDF page preview pane** — showing the original PDF page with the evidence region boxed. Needs a PDF renderer and bbox grounding that is not yet reliable for all tracks.
- **Term-glossary hover** — popping a bilingual term map on hover over medical tokens. Requires terminology persistence that lives in the translator module; separate feature.
