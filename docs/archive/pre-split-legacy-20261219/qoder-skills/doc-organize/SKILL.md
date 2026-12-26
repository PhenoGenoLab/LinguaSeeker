---
name: doc-organize
description: Organize docs/ directory — structure audit, cleanup, plan completion verification, archiving, and README index sync
source: auto-skill
extracted_at: '2026-06-01T13:57:19.044Z'
---

# doc-organize

Organize the `docs/` directory after documentation changes or plan completions. This skill covers structural cleanup, plan completion verification against the codebase, archiving, and index synchronization.

## When to trigger

- `docs/` directory has new, modified, or deleted files
- A plan is suspected to be completed and ready for archiving
- User explicitly asks to organize or clean up docs

## Procedure

### Phase 1: Structure Audit

1. **Full recursive scan** of `docs/` — list all files and subdirectories recursively.
2. **Read `docs/README.md`** to understand the intended structure and classification rules.
3. **Classify each file** by reading its first ~20 lines — identify status markers (`completed`, `merged`, `archived`, `draft`, `active`, `planned`).

### Phase 2: Issue Detection

Check for these common problems:

| Issue | Detection | Fix |
|---|---|---|
| Malformed directory names | Literal brace-expansion artifacts (e.g. `{archive/`) | `rm -rf` (always empty, untracked) |
| Editor backup files | `*.orig`, `*~`, `*.bak` | Delete |
| Undocumented directories | Compare filesystem against README structure | Add to README |
| Misplaced files | File status doesn't match directory classification | Move to correct directory |
| Stale references | README links to files that no longer exist | Update or remove |

### Phase 3: Plan Completion Verification

Before archiving a plan, verify **every task** against the actual codebase:

1. **Read the full plan** (may be 1000+ lines, paginate if needed).
2. **Extract each task's checklist**: modified files, created files, key functions/classes, test file names.
3. **Verify implementation** for each task:
   - Does the modified file contain the expected code changes?
   - Does the created test file exist with the specified test functions?
   - For migrations: does the migration file exist?
4. **Classify each task**: `DONE` / `PARTIAL` / `NOT DONE`.
5. **Report gaps** to the user — do NOT auto-archive if any task is incomplete.

#### Efficient parallel verification

Use subagents to verify groups of 3-4 tasks in parallel. Each subagent checks:
- Source file contents (grep or read for key signatures)
- Test file existence and test function names
- Migration files (if applicable)

### Phase 4: Gap Filling (only if user requests)

If tasks are `PARTIAL` or `NOT DONE` and the user asks to complete them:

1. Read the plan's task specification for the gap.
2. Implement the missing code/test following the plan's TDD steps.
3. Run the relevant tests to verify.
4. Re-verify the task status.

### Phase 5: Archive & Index Sync

1. **Move plan**: `mv docs/plans/<file>.md docs/archive/plans/<file>.md`
2. **Update `docs/README.md`**:
   - Remove entry from "Active Implementation Plans" table
   - Add entry to "Completed Plans" table with status summary
   - Verify all links resolve
3. **Check for other plans** that may also be ready for archiving.

## Key principles

- **Never archive without verification** — a plan in `plans/` is assumed active until every task is verified DONE against the codebase.
- **README is the source of truth** for directory classification — if a directory exists but isn't in README, either add it or investigate why.
- **Parallel verification** with subagents is critical for large plans (10+ tasks) — serial verification is too slow.
- **Don't touch completed/archived content** — only move files, don't rewrite their content during archiving.

## Directory structure reference

```text
docs/
├── active/           # Living reference documents (PRD, tech stack, guidelines)
├── plans/            # Active date-stamped implementation plans
├── planned/          # Planned work that has not started
├── codereview/       # Active code reviews (empty when all reviews are resolved)
├── diagrams/         # Mermaid flowcharts (.mmd)
├── archive/
│   ├── plans/        # Completed or superseded plans
│   └── codereview/   # Completed code reviews
└── templates/        # Reusable documentation templates
```
