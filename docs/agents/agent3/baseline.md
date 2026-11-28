# Baseline (Agent 3, tester), 2026-11-27

Worktree: `.claude/worktrees/agent-a6882a92cf767f87b`, branch `worktree-agent-a6882a92cf767f87b`,
based on `main` at `9e5fca1` (merge of #55). Windows 11, nothing changed outside
`docs/agents/agent3/` (caches, `frontend/node_modules`, `frontend/dist` are git-ignored).

## Environment

| Item | Value |
|---|---|
| Python | 3.13.15, the user's global install (no venv in the main checkout or the worktree). Every package in `requirements.txt` is already installed there (fastapi 0.162.0, SQLAlchemy 2.1.6, pydantic 2.14.1) |
| ruff | 0.17.2 |
| Node / npm | v24.22.1 / 11.19.1 |
| AI | `LLM_PROVIDER=stub`, no network, no key (`tests/conftest.py` also sets this and empties the other keys) |
| CI | none: `.github/` holds only `pull_request_template.md`, so nothing runs these checks on a PR |

## Backend

| Command (from the worktree root) | Result |
|---|---|
| `ruff check .` | **All checks passed** (0 errors), exit 0 |
| `ruff format --check .` | **6 files would be reformatted** (`src/planner/scheduler.py`, `src/planner/service.py`, `tests/auth/test_account.py` and 3 more), 187 already formatted. AGENTS.md only requires `ruff check`; noted as BUG-21 |
| `LLM_PROVIDER=stub python -m pytest -q -o addopts=""` | **571 passed, 0 failed, 0 skipped, 1 warning**, 78.8 s. The warning: `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2` (from `fastapi/testclient.py`) |

## Frontend (`frontend/`)

| Command | Result |
|---|---|
| `npm ci` | 197 packages installed, 0 vulnerabilities, exit 0 |
| `npm run lint` (`oxlint src`) | **0 errors, 15 warnings**, exit 0: 8 `react(purity)` (`Date.now()` / `new Date()` during render in `MockExamHint.tsx`, `Flashcards.tsx`, `FreeTimeEditor.tsx`, `PlanPreview.tsx`, `CalendarView.tsx`), 4 `react(set-state-in-effect)`, 2 `react(immutability)` (`CalendarView.tsx:207-208`), 1 `react(only-export-components)` |
| `npx vitest run` | **7 files, 35 tests passed**, 0 failed, 0.75 s |
| `npm run build` (`tsc -b && vite build`) | **Success**, type check clean. Warning: main chunk `index-*.js` is 1,365.93 kB (405 kB gzip), over Vite's 500 kB limit |
| `npx prettier --check src` | **1 file not formatted**: `src/lib/dates.ts` (exit 1) |

## Contract checks I ran (scripts kept in my scratchpad, not committed)

| Check | Result |
|---|---|
| Backend OpenAPI operations vs `docs/api.md` rows vs frontend `api()` calls | **112 operations; every one is in docs/api.md, and every frontend call hits an existing method + path.** No route is missing on either side and no route is unused |
| `frontend/src/api/schema.d.ts` vs the live OpenAPI | **In sync**: same paths, and the fields of all 108 object models match |
| Functions never called (graph, see below) | **None**: the only nodes with no incoming edge are FastAPI handlers, Pydantic validators and SQLAlchemy hooks, which are called by decorators |

## The graph

`graphify` 0.x is installed (`C:\Users\Skadi\AppData\Local\Programs\Python\Python313\Scripts\graphify`).
There is no `--update` flag; the matching command is `graphify update <path>` (AST only, no LLM).

- `graphify update src` in the worktree: **1736 nodes, 4663 edges, 108 communities** for today's
  `src/`. I moved its output out of `src/` (it is git-ignored anyway).
- The full graph from 2026-11-26 (`graphify-out/graph.json` in the main checkout, 4493 nodes,
  12956 edges, docs and frontend included) was used as the map for the docs and the frontend.
- Import cycles reported by the graph (`src/db.py ↔ src/models/tables.py`,
  `src/ai/llm.py ↔ src/ai/openai_compat.py`) are both lazy imports inside functions; they work and
  are not bugs.

The graph shows the wiring is complete: no orphan functions, no dead routes. The "broken
pipelines" are in the **data passed between the steps**: a value of the wrong shape, an unchecked
LLM field, a step that reads a different source than the next step (see `bug-list.md`).

## Runtime probes

Bugs marked "confirmed (probe)" in `bug-list.md` were reproduced with a script that copies the
setup of `tests/conftest.py` (throwaway SQLite, stub AI) and calls the API through `TestClient`
with `raise_server_exceptions=False`. The text-split hang (BUG-01) was reproduced by calling
`src.library.parsing` in a child process with a 5-second limit. Every repro is written out in
the bug list so it can become a frozen test.
