# Evidence Detail Traceability Highlights Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a clickable Evidence detail flow where each search result opens a detail page showing evidence-item distribution, original/translated evidence-chain traceability, and highlighted spans for each evidence item.

**Architecture:** Keep the frontend scope inside the existing Evidence module only. Backend stays in Phase 4 vertical slice: `api/v1` routes delegate to `core/visualize_evidence_with_expert_in_loop`, which queries `canonical_evidence_items`, `run_evidence_items`, `source_document_identifiers`, and optional entity bindings with typed Pydantic contracts. The detail page uses the search row `group_id` as the aggregate key and existing `canonical_evidence_id` values as drill-down anchors for source linking.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, PostgreSQL JSONB, pytest; Next.js App Router, React 18, TypeScript, React Query, Axios, Tailwind, lucide-react.

---

## Current State Notes

- Frontend has only two product modules: Chat and Evidence. Do not add a Dashboard module.
- Evidence search rows are currently pivoted from `canonical_evidence_items.active_payload['group_id']` and paginated.
- Existing source-link endpoint works per canonical evidence item: `GET /api/v1/source-link/{canonical_evidence_id}/bilingual`.
- Existing source linker only returns one original span and one translated span for a single evidence item. Detail needs a group-level aggregate view for all evidence items under one `group_id`.
- Source span data currently comes from `run_evidence_items.source_span`, with fallback text in `text_snippet`, `start_offset`, `end_offset`, and `page`.

## Success Criteria

1. Evidence search table rows are clickable.
2. Clicking a row opens `/evidence/[groupId]` without adding a new frontend module.
3. Detail page fetches `GET /api/v1/evidence/groups/{group_id}`.
4. Backend returns a typed group detail response with summary fields, item distribution, evidence items, and bilingual trace spans.
5. Detail page shows distribution by category/field/status/track.
6. Detail page shows original and translated evidence-chain panes with highlights.
7. Each evidence item can be selected; selected item highlights in distribution, item list, and source panes.
8. Pagination on the list page remains intact.
9. No raw `dict` return annotations are introduced in backend function signatures.
10. Tests cover backend contracts, service aggregation, route wiring, and frontend type-check/build.

---

### Task 1: Add Backend Detail Contracts

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py`

**Step 1: Write failing contract tests**

Append tests to `backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py`:

```python
[已省略 67 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from uuid import uuid4
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py::test_evidence_group_detail_contract_accepts_traceability_payload -v
```

Expected: FAIL with import error for missing classes.

**Step 3: Add Pydantic contracts**

Append after `EvidenceSearchResponse` in `backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py`:

```python
[已省略 61 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：class EvidenceFieldDistribution(BaseModel):
```

**Step 4: Run test to verify it passes**

Run:

```bash
cd backend
uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py::test_evidence_group_detail_contract_accepts_traceability_payload -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/contracts.py backend/tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py
git commit -m "feat: add evidence group detail contracts"
```

---

### Task 2: Add Group Detail Service Method

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py`
- Test: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py`

**Step 1: Create failing service tests**

Create `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py` if missing:

```python
[已省略 123 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：from __future__ import annotations
```

**Step 2: Run test to verify it fails**

Run:

```bash
cd backend
uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py::test_get_group_detail_pivots_distribution_and_traces -v
```

Expected: FAIL with `AttributeError: 'SearchService' object has no attribute 'get_group_detail'`.

**Step 3: Implement service helpers and method**

Modify `backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py`:

- Remove unused `func` import if still unused.
- Import contracts:

```python
from src.core.visualize_evidence_with_expert_in_loop.contracts import (
    EvidenceChainHighlight,
    EvidenceFieldDistribution,
    EvidenceGroupDetailResponse,
    EvidenceGroupItem,
    EvidenceSearchResponse,
    EvidenceSearchResult,
    EvidenceTrackTrace,
)
from src.dao.postgresql.models import (
    CanonicalEvidenceItem,
    RunEvidenceItem,
    SourceDocumentIdentifier,
)
```

Add helper functions near `_coerce_str`:

```python
def _category_from_field_id(field_id: str) -> str | None:
    if "." not in field_id:
        return field_id or None
    return field_id.split(".", 1)[0]


def _build_highlight(source_span: dict[str, object]) -> EvidenceChainHighlight | None:  # noqa: dict-return
    if not source_span:
        return None
    text = str(source_span.get("text_snippet") or "")
    start = int(source_span.get("start_offset") or 0)
    raw_end = source_span.get("end_offset")
    end = int(raw_end) if raw_end is not None and int(raw_end) >= start else len(text)
    return EvidenceChainHighlight(
        text=text,
        highlight_start=max(start, 0),
        highlight_end=min(end, len(text)) if text else max(end, 0),
        page=source_span.get("page") if isinstance(source_span.get("page"), int) else None,
        source_span=source_span,
    )
```

Add method inside `SearchService`:

```python
[已省略 118 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：async def get_group_detail(self, *, group_id: str) -> EvidenceGroupDetailResponse:
```

Also import `NoResultFound`:

```python
from sqlalchemy.exc import NoResultFound
```

**Step 4: Run service test**

Run:

```bash
cd backend
uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py::test_get_group_detail_pivots_distribution_and_traces -v
```

Expected: PASS.

**Step 5: Run existing source-link tests for regression**

Run:

```bash
cd backend
uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_source_linker.py tests/api/test_source_link_api.py -v
```

Expected: PASS.

**Step 6: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/search_service.py backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py
git commit -m "feat: aggregate evidence group detail"
```

---

### Task 3: Add Group Detail API Route

**Files:**
- Modify: `backend/src/api/v1/evidence.py`
- Test: `backend/tests/api/test_evidence_api.py`

**Step 1: Write failing route tests**

Append to `backend/tests/api/test_evidence_api.py`:

```python
[已省略 51 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：@pytest.mark.asyncio
```

**Step 2: Run tests to verify they fail**

Run:

```bash
cd backend
uv run pytest tests/api/test_evidence_api.py::test_get_evidence_group_detail tests/api/test_evidence_api.py::test_get_evidence_group_detail_returns_404 -v
```

Expected: FAIL with route not found or missing service method.

**Step 3: Add route before `/{canonical_evidence_id}` patch route**

Modify imports in `backend/src/api/v1/evidence.py`:

```python
from src.core.visualize_evidence_with_expert_in_loop.contracts import (
    EvidenceGroupDetailResponse,
    EvidencePatchRequest,
    EvidenceSearchResponse,
    PatchResultResponse,
)
```

Add route above the `@router.patch("/{canonical_evidence_id}"...)` route to avoid path ambiguity:

```python
@router.get("/groups/{group_id}", response_model=EvidenceGroupDetailResponse)
async def get_evidence_group_detail(
    group_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> EvidenceGroupDetailResponse:
    """Return grouped evidence detail with distribution and traceability."""
    service = SearchService(session)
    try:
        return await service.get_group_detail(group_id=group_id)
    except NoResultFound:
        raise HTTPException(status_code=404, detail="Evidence group not found")
```

**Step 4: Run API tests**

Run:

```bash
cd backend
uv run pytest tests/api/test_evidence_api.py -v
```

Expected: PASS.

**Step 5: Commit**

```bash
git add backend/src/api/v1/evidence.py backend/tests/api/test_evidence_api.py
git commit -m "feat: expose evidence group detail api"
```

---

### Task 4: Add Frontend Detail Types and API Client

**Files:**
- Modify: `frontend/src/features/evidence-search/types/evidenceSearch.ts`
- Modify: `frontend/src/features/evidence-search/services/evidenceSearch.ts`
- Modify: `frontend/src/features/evidence-search/index.ts`

**Step 1: Add frontend type definitions**

Modify `frontend/src/features/evidence-search/types/evidenceSearch.ts` and append:

```typescript
[已省略 52 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行：export interface EvidenceFieldDistribution {
```

**Step 2: Add API client function**

Modify `frontend/src/features/evidence-search/services/evidenceSearch.ts`:

```typescript
import type {
  EvidenceGroupDetailResponse,
  EvidenceSearchQuery,
  EvidenceSearchResponse,
} from "../types/evidenceSearch";

export async function getEvidenceGroupDetail(
  groupId: string,
): Promise<EvidenceGroupDetailResponse> {
  const { data } = await apiClient.get<EvidenceGroupDetailResponse>(
    `/evidence/groups/${encodeURIComponent(groupId)}`,
  );
  return data;
}
```

**Step 3: Export types**

Modify `frontend/src/features/evidence-search/index.ts` to export the new types:

```typescript
export type {
  EvidenceChainHighlight,
  EvidenceFieldDistribution,
  EvidenceGroupDetailResponse,
  EvidenceGroupItem,
  EvidenceSearchQuery,
  EvidenceSearchResult,
  EvidenceSearchResponse,
  EvidenceTrackTrace,
} from "./types/evidenceSearch";
```

**Step 4: Run type check**

Run:

```bash
cd frontend
npm run type-check
```

Expected: PASS except any unrelated pre-existing `ChatView.tsx` duplicate identifier error. If that unrelated error exists, run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 5: Commit**

```bash
git add frontend/src/features/evidence-search/types/evidenceSearch.ts frontend/src/features/evidence-search/services/evidenceSearch.ts frontend/src/features/evidence-search/index.ts
git commit -m "feat: add evidence detail frontend contracts"
```

---

### Task 5: Add Detail Hook

**Files:**
- Create: `frontend/src/features/evidence-search/hooks/useEvidenceGroupDetail.ts`
- Modify: `frontend/src/features/evidence-search/index.ts`

**Step 1: Create hook**

Create `frontend/src/features/evidence-search/hooks/useEvidenceGroupDetail.ts`:

```typescript
"use client";

import { useQuery } from "@tanstack/react-query";
import { getEvidenceGroupDetail } from "../services/evidenceSearch";

export function useEvidenceGroupDetail(groupId: string) {
  const query = useQuery({
    queryKey: ["evidence", "group-detail", groupId],
    queryFn: () => getEvidenceGroupDetail(groupId),
    enabled: !!groupId,
  });

  return {
    detail: query.data,
    isLoading: query.isLoading,
    isFetching: query.isFetching,
    error: query.error,
    refetch: query.refetch,
  };
}
```

**Step 2: Export hook**

Modify `frontend/src/features/evidence-search/index.ts`:

```typescript
export { useEvidenceGroupDetail } from "./hooks/useEvidenceGroupDetail";
```

**Step 3: Type check**

Run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 4: Commit**

```bash
git add frontend/src/features/evidence-search/hooks/useEvidenceGroupDetail.ts frontend/src/features/evidence-search/index.ts
git commit -m "feat: add evidence group detail hook"
```

---

### Task 6: Make Search Rows Navigate to Detail Page

**Files:**
- Modify: `frontend/src/features/evidence-search/components/EvidenceResultsTable.tsx`

**Step 1: Add navigation prop**

Modify props:

```typescript
interface EvidenceResultsTableProps {
  results: EvidenceSearchResult[];
  total: number;
  page: number;
  pageSize: number;
  isLoading?: boolean;
  onPageChange?: (page: number) => void;
  onRowClick?: (item: EvidenceSearchResult) => void;
}
```

Destructure `onRowClick` and update `<tr>`:

```tsx
<tr
  key={item.group_id}
  onClick={() => onRowClick?.(item)}
  className="cursor-pointer transition-colors hover:bg-gray-50"
>
```

**Step 2: Wire router in `EvidenceSearchView`**

Modify `frontend/src/features/evidence-search/components/EvidenceSearchView.tsx`:

```typescript
import { useRouter } from "next/navigation";
```

Inside component:

```typescript
const router = useRouter();
```

Pass callback:

```tsx
onRowClick={(item) => {
  router.push(`/evidence/${encodeURIComponent(item.group_id)}`);
}}
```

**Step 3: Type check**

Run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 4: Manual browser check**

Run frontend dev server if needed:

```bash
cd frontend
nvm use
npm run dev
```

Open `/evidence`, click a row. Expected: browser navigates to `/evidence/<encoded-group-id>` and shows Next.js 404 until Task 9 creates the page.

**Step 5: Commit**

```bash
git add frontend/src/features/evidence-search/components/EvidenceResultsTable.tsx frontend/src/features/evidence-search/components/EvidenceSearchView.tsx
git commit -m "feat: make evidence rows navigable"
```

---

### Task 7: Add Highlight Renderer Component

**Files:**
- Create: `frontend/src/features/evidence-search/components/EvidenceHighlightText.tsx`
- Modify: `frontend/src/features/evidence-search/index.ts`

**Step 1: Create component**

Create `frontend/src/features/evidence-search/components/EvidenceHighlightText.tsx`:

```tsx
[已省略 45 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："use client";
```

**Step 2: Export component**

Modify `frontend/src/features/evidence-search/index.ts`:

```typescript
export { EvidenceHighlightText } from "./components/EvidenceHighlightText";
```

**Step 3: Type check**

Run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 4: Commit**

```bash
git add frontend/src/features/evidence-search/components/EvidenceHighlightText.tsx frontend/src/features/evidence-search/index.ts
git commit -m "feat: add evidence highlight renderer"
```

---

### Task 8: Add Detail View Component

**Files:**
- Create: `frontend/src/features/evidence-search/components/EvidenceDetailView.tsx`
- Modify: `frontend/src/features/evidence-search/index.ts`

**Step 1: Create detail view**

Create `frontend/src/features/evidence-search/components/EvidenceDetailView.tsx`:

```tsx
[已省略 159 行代码/补丁块（2026-12-08 精简，原文见 git 历史）]
首行："use client";
```

**Step 2: Export component**

Modify `frontend/src/features/evidence-search/index.ts`:

```typescript
export { EvidenceDetailView } from "./components/EvidenceDetailView";
```

**Step 3: Type check**

Run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 4: Commit**

```bash
git add frontend/src/features/evidence-search/components/EvidenceDetailView.tsx frontend/src/features/evidence-search/index.ts
git commit -m "feat: add evidence detail view"
```

---

### Task 9: Add Detail Page Route

**Files:**
- Create: `frontend/app/(dashboard)/evidence/[groupId]/page.tsx`

**Step 1: Create page**

Create `frontend/app/(dashboard)/evidence/[groupId]/page.tsx`:

```tsx
import { EvidenceDetailView } from "@/features/evidence-search";
import { PageHeader } from "@/components/layout/PageHeader";

interface EvidenceDetailPageProps {
  params: Promise<{ groupId: string }>;
}

export default async function EvidenceDetailPage({ params }: EvidenceDetailPageProps) {
  const { groupId } = await params;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Evidence Detail"
        description="Review evidence distribution and bilingual traceability for this group."
      />
      <EvidenceDetailView groupId={groupId} />
    </div>
  );
}
```

If the project’s Next.js version expects non-Promise params, adjust only this signature:

```tsx
interface EvidenceDetailPageProps {
  params: { groupId: string };
}

export default function EvidenceDetailPage({ params }: EvidenceDetailPageProps) {
  return <EvidenceDetailView groupId={params.groupId} />;
}
```

Use whichever pattern matches existing dynamic pages in `frontend/app/(dashboard)/chat/[sessionId]/page.tsx`.

**Step 2: Type check**

Run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 3: Manual browser check**

Run:

```bash
cd frontend
nvm use
npm run dev
```

Open `/evidence`, click a row. Expected:
- URL changes to `/evidence/<encoded-group-id>`
- Detail page renders summary card, distribution panel, item list, and traceability panes
- Missing spans render “No source span available.” instead of crashing

**Step 4: Commit**

```bash
git add frontend/app/'(dashboard)'/evidence/'[groupId]'/page.tsx
git commit -m "feat: add evidence detail route"
```

---

### Task 10: Add Backend Integration Coverage for Real Query Shape

**Files:**
- Modify: `backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py`

**Step 1: Add helper-level tests for span clamping and list conversion**

Add tests:

```python
from src.core.visualize_evidence_with_expert_in_loop.search_service import (
    _build_highlight,
    _coerce_str,
)


def test_coerce_str_joins_list_values():
    assert _coerce_str(["BRCA1", "BRCA2"]) == "BRCA1, BRCA2"


def test_build_highlight_clamps_invalid_offsets():
    highlight = _build_highlight({
        "text_snippet": "BRCA1 was detected.",
        "start_offset": 0,
        "end_offset": 200,
        "page": 3,
    })

    assert highlight is not None
    assert highlight.highlight_end == len("BRCA1 was detected.")
    assert highlight.page == 3
```

**Step 2: Run tests**

Run:

```bash
cd backend
uv run pytest tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py -v
```

Expected: PASS.

**Step 3: Commit**

```bash
git add backend/tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py
git commit -m "test: cover evidence trace helpers"
```

---

### Task 11: Update Documentation

**Files:**
- Modify: `backend/src/core/visualize_evidence_with_expert_in_loop/README.md`
- Modify: `frontend/src/features/evidence-search/README.md`
- Modify: `progress.txt`

**Step 1: Update backend module README**

Add a section to `backend/src/core/visualize_evidence_with_expert_in_loop/README.md`:

```markdown
## Evidence Group Detail

`GET /api/v1/evidence/groups/{group_id}` returns a group-level detail payload. It joins field-level rows by `active_payload.group_id`, pivots summary values, computes distribution counts, and attaches original/translated source highlights from `run_evidence_items.source_span`.

The endpoint is used by the Evidence frontend detail page for:
- evidence item distribution by category, field, status, and track
- selectable field-level evidence items
- original/translated traceability panes
- highlighted source snippets
```

**Step 2: Update frontend feature README**

Add a section to `frontend/src/features/evidence-search/README.md`:

```markdown
## Detail View

The evidence list routes each row to `/evidence/[groupId]`. The detail page calls `GET /api/v1/evidence/groups/{group_id}` and renders summary metadata, evidence distribution, item list, and bilingual traceability highlights.

The frontend remains inside the existing Evidence module. No Dashboard module is introduced.
```

**Step 3: Record progress**

Append to `progress.txt`:

```text
[2026-06-07] [Evidence detail traceability highlights] [Completed]
- Added clickable evidence row detail route under existing Evidence module
- Added group-level detail API with distribution and original/translated traceability
- Added source highlight rendering for evidence-chain review
```

**Step 4: Commit**

```bash
git add backend/src/core/visualize_evidence_with_expert_in_loop/README.md frontend/src/features/evidence-search/README.md progress.txt
git commit -m "docs: document evidence detail traceability"
```

---

### Task 12: Final Verification

**Files:**
- No code changes unless verification finds defects.

**Step 1: Backend targeted tests**

Run:

```bash
cd backend
uv run pytest \
  tests/core/visualize_evidence_with_expert_in_loop/test_contracts.py \
  tests/core/visualize_evidence_with_expert_in_loop/test_search_service.py \
  tests/api/test_evidence_api.py \
  tests/api/test_source_link_api.py \
  -v
```

Expected: PASS.

**Step 2: Backend lint**

Run:

```bash
cd backend
uv run ruff check src/core/visualize_evidence_with_expert_in_loop src/api/v1/evidence.py tests/core/visualize_evidence_with_expert_in_loop tests/api/test_evidence_api.py
```

Expected: PASS.

**Step 3: Frontend type check**

Run:

```bash
cd frontend
npm run type-check
```

Expected: PASS. If a pre-existing unrelated `ChatView.tsx` duplicate identifier error remains, record it in final notes and run:

```bash
cd frontend
npx tsc --noEmit -p tsconfig.json 2>&1 | grep -v "ChatView.tsx"
```

Expected: no output.

**Step 4: Frontend lint**

Run:

```bash
cd frontend
npm run lint
```

Expected: PASS.

**Step 5: Manual API check**

Use a real `group_id` from search results:

```bash
curl -s "http://localhost:8000/api/v1/evidence/search?page=1&page_size=1" | python -m json.tool
```

Copy `.items[0].group_id`, then:

```bash
curl -s "http://localhost:8000/api/v1/evidence/groups/<url-encoded-group-id>" | python -m json.tool
```

Expected:
- `items` is non-empty
- `distribution.by_category` is non-empty
- `traces` length equals `items` length or includes every item with nullable spans

**Step 6: Manual UI check**

Run:

```bash
cd frontend
nvm use
npm run dev
```

Open `/evidence`:
- Search rows have non-empty gene/disease data where present
- Pagination controls still work
- Clicking a row opens detail page
- Detail page shows distribution badges
- Selecting evidence items updates highlighted source panes
- Missing original/translated span does not crash the page

**Step 7: Final commit if fixes were needed**

If verification required fixes:

```bash
git add <changed-files>
git commit -m "fix: stabilize evidence detail traceability"
```

---

## Risks and Guardrails

- **Group IDs are long and contain punctuation.** Always `encodeURIComponent` on navigation and `decodeURIComponent` in the page before API calls.
- **Some source documents have no PMID/DOI identifiers.** UI must show `—`, not fail.
- **Some evidence items have only original or only translated spans.** Trace panes must allow nulls.
- **`active_payload` is heterogeneous JSONB.** Use typed response models at API boundary; keep raw JSON handling local to service internals.
- **Frontend scope is only Chat and Evidence.** Do not add Dashboard or Pipeline navigation while implementing this feature.
- **Existing workspace may be dirty.** Do not revert unrelated files.
