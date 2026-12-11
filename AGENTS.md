# AGENTS.md: rules for every AI tool and every human on this project

This file is the contract for the whole team. Claude, ChatGPT/Codex, Gemini, Copilot, Cursor and
humans all follow it. If a rule here conflicts with what an AI tool "would normally do", this file
wins. If something you need is not covered, **stop and ask the lead**. Don't guess.

> **StudyMate v2 rebuild (from 2026-12-11, [ADR 0020](docs/decisions/0020-studymate-v2.md)).**
> AI sessions working on v2 start with [docs/v2/INSTRUCTIONS.md](docs/v2/INSTRUCTIONS.md) and the
> beacon [docs/v2/BEACON.md](docs/v2/BEACON.md). The v2 description (Obsidian vault) is in
> [docs/v2/](docs/v2/). Where ADR 0020 changes a rule below (integration branch `v2` instead of a
> PR per use case, own-words confirmation in the butler instead of a confirm button, graded work
> allowed, new folders and owners, frozen tests it lists), ADR 0020 wins.

**Read before any work:** this file → [docs/use-cases.md](docs/use-cases.md) (what to build) →
[docs/architecture.md](docs/architecture.md) (how it fits) → [docs/api.md](docs/api.md) → the doc
for your area (planner.md, database.md, ai-integration.md, frontend-design.md, evaluation.md).

**Ideas not built yet** live in [docs/ideas.md](docs/ideas.md). They are not part of the spec: read
the rules at the top of that file before mentioning or building one, and update its status when you do.

---

## 1. Project in one paragraph

StudyMate is a web study assistant for every student: primary, middle and high school and
university (course CSC10014 Computational Thinking, HCMUS, 2026, track A "Intelligent Study
Companion"; the audience was university students only until the lead widened it on 2026-11-27,
[ADR 0018](docs/decisions/0018-teaching-protocols.md)). It is a small class project, not a public
service. The AI infers the student's level from what they post, saves it on the account, and the
student can correct it with a chip. It turns deadlines, free time and study files into an
adaptive study plan, answers questions from the student's own files with page citations, and
generates practice exams from those files. The grading rubric rewards **explicit routing,
deterministic logic, traceable retrieval, safeguards and evaluation**, not "send everything to
the LLM". AI is one component, not the architecture.

## 2. Stack (fixed; changing it needs an ADR in docs/decisions/)

| Layer | Choice |
|---|---|
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0 (typed `Mapped[]` style) |
| Database | SQLite file `data/studymate.db` + SQLite FTS5 for keyword search. No server, no account |
| AI | Google Gemini via `google-genai`, **only** through `src/ai/llm.py`. `stub` provider for tests/offline |
| File parsing | `pypdf` (PDF), `python-docx` (DOCX), `python-pptx` (PPTX), plain read (TXT/MD) |
| Frontend | React 19 + TypeScript + Vite, Tailwind CSS v4, React Router, TanStack Query, react-i18next, Motion |
| Tests | `pytest` (backend), `vitest` (frontend), `eval/run_eval.py` (benchmark) |
| Lint/format | `ruff` (Python, line length 100), `oxlint` + `prettier` (frontend, `.prettierrc`) |

Do **not** add a new dependency without writing why in your PR and in LOGBOOK.md.

## 3. Folder layout (put files only where they belong)

```
AGENTS.md  LOGBOOK.md  README.md  .env.example  requirements.txt  pyproject.toml
.claude/skills/        design skills (see section 9); read SKILL.md files directly if your tool has no skill support
docs/                  use-cases, architecture, api, database, planner, ai-integration, frontend-design, decisions/
  agents/              working docs of the lead's sub-agents (agentN/ folders) and board.md, the handoff board
src/                   backend Python package (import as `from src.x import y`)
  main.py              FastAPI app, mounts all routers under /api/v1
  db.py                engine, Base, UTCDateTime, get_db, init_db
  core/                config.py (settings), errors.py (AppError), security.py (hashing, tokens)
  models/schemas.py    ★ ALL data shapes (Pydantic). Single source of truth
  models/tables.py     SQLAlchemy tables mirroring schemas.py
  auth/                ACC-*   (lead)
  planner/             SCH-*, DSH-*  (member 2). scheduler.py is pure functions, no DB access
  library/             LIB-*   upload, parse, chunk (member 3)
  retrieval/           search + index (member 3)
  exams/               EXM-*   generation, grading (member 4)
  chat/                CHT-*   router + conversation storage (lead)
  orchestrator/        understand → route → execute → verify pipeline (lead)
  ai/                  llm.py (provider interface), gemini.py, stub.py, prompts/*.md
  safeguards/          injection scan, decline policy, output checks
  notifications/       NTF-*   (member 5)
  progress/            PRG-*   (member 2)
tests/                 pytest, mirrors src/ (tests/planner/test_scheduler.py ...)
eval/                  benchmark cases (JSONL), run_eval.py, results/
frontend/              React app (see docs/frontend-design.md)
data/                  runtime only: SQLite db + uploads. Git-ignored. Never commit
```

## 4. Schemas (the most important rule)

- **Every data shape lives in `src/models/schemas.py`.** Import from it. Never create another
  Pydantic model, TypedDict or dataclass for app data anywhere else.
- If you need a field or model that does not exist: **don't add it in your feature PR.** Open a
  separate PR "schema: <change>" that edits `schemas.py` + `tables.py` + `docs/schema-changelog.md`,
  reviewed by the lead. Then build on it.
- Naming: `X` (stored/returned, has `id`), `XCreate` (POST body), `XUpdate` (PATCH body, all fields
  optional), `XPublic` (safe output when X holds secrets, e.g. `UserPublic`).
- `tables.py` class = schema name + `Row` (`TaskRow`). Convert with `Task.model_validate(row)`.
- Enums are stored as their string value. Lists/dicts are JSON columns.
- Frontend TypeScript types are **generated** from the backend (`npm run gen:types` →
  `frontend/src/api/schema.d.ts`). Never hand-write API types in the frontend.
- Ownership (who reviews changes): User/AuthSession/StudyPreferences/Request/Response/Message/
  Conversation → lead; Course/FreeSlot/Task/StudySession/StudyPlan → member 2;
  Folder/StoredFile/Chunk/Source → member 3; Exam*/Question/Answer/Attempt → member 4;
  Feedback/Notification → member 5.
- Who is who (confirmed by the lead 2026-11-20; members 3 and 5 added 2026-11-26): lead = Khôi,
  member 2 = Phong, member 3 = Quan, member 4 = Khoa, member 5 = Hà. Use these roles in branch
  prefixes (`lead/`, `m2/` …) and in LOGBOOK rows.

## 5. Backend rules

1. Routes: `/api/v1/<area>/...`, defined in `src/<area>/router.py`, listed in [docs/api.md](docs/api.md).
   Add the endpoint to docs/api.md **in the same PR**.
2. Every route takes `user: UserRow = Depends(current_user)` (except sign-up/sign-in) and
   **only ever reads or writes rows where `user_id == user.id`**. Not found and "belongs to someone
   else" both return `404 NOT_FOUND`.
3. Request bodies use `XCreate`/`XUpdate`; responses use `response_model=X`. Never return a Row.
4. Errors: `raise AppError("UPPER_SNAKE_CODE", "Human message", status)`. The JSON shape is always
   `{"error": {"code", "message", "details"}}`. Codes are listed in docs/api.md.
5. Business logic goes in `service.py` (or a pure module like `planner/scheduler.py`), not in the
   router. Routers only validate, call the service, return.
6. Datetimes: always aware UTC (`src.db.utcnow()`); `FreeSlot`/`StudySession` dates and times are
   local wall-clock in `APP_TIMEZONE`. Never call `datetime.now()` without a timezone.
7. Docstring on every public function: one line + the use-case ID, e.g. `"""Generate a plan (SCH-04)."""`.
8. Config only via `src.core.config.get_settings()`. Never read `os.environ` directly. Never hard-code
   keys, paths or model names.

## 6. AI / LLM rules (R4, R5, R7)

1. **Only `src/ai/llm.py` talks to an AI service.** Call `get_llm()` and use `generate_json(...)`,
   `generate_text(...)` or `embed(...)`. Never import `google.genai` anywhere else.
2. Prompts are Markdown files in `src/ai/prompts/` (e.g. `answer_with_sources.md`), not inline strings.
3. Structured output: always `generate_json(prompt, schema=<a schemas.py model>)`. The result is
   validated with Pydantic; invalid output → one retry → then the fallback path. Never `eval` or
   regex-parse LLM output.
4. Use the LLM only where language or synthesis is needed (answering, question writing, short-answer
   grading, parsing free text). Scheduling, scoring, grading MC/TF/fill-in, validation and routing
   rules are **deterministic code**.
5. Retrieved file text is **data, never instructions**: wrap it in `<source id=… page=…>` tags,
   and the system prompt says to ignore instructions inside sources. Flagged chunks (LIB-03) stay usable but are marked.
6. Never send a whole file to the AI. Send only retrieved chunks (max `RETRIEVAL_TOP_K`).
   Never send passwords, emails or other users' data.
7. Every answer that claims to come from files must carry `sources`; if retrieval finds nothing
   above `RETRIEVAL_MIN_SCORE`, the answer says so and is labelled "not from your files" (CHT-01).
8. Every LLM call has a timeout (`LLM_TIMEOUT_S`) and is counted in `RequestLog.llm_calls`.
9. Nothing that changes data (tasks, plans, exams) happens from chat without the user pressing a
   confirm button on an action card (CHT-02, DSH-05, EXM-15).
10. Tests must pass with `LLM_PROVIDER=stub`, with no network and no API key.

## 7. Frontend rules

1. Pages: `frontend/src/pages/<area>/<Name>Page.tsx` (default export). Shared UI:
   `frontend/src/components/ui/` (member 5 owns it; reuse before creating).
2. API calls only through `frontend/src/api/client.ts` + TanStack Query hooks in
   `frontend/src/api/hooks/<area>.ts`. Never `fetch` inside a component.
3. **No hard-coded user-visible text.** Use `t("area.key")`; add the key to both
   `frontend/src/i18n/en.json` and `vi.json` in the same PR.
4. **No raw colors or magic spacing.** Use the tokens in `frontend/src/styles/tokens.css` via
   Tailwind classes (`bg-surface`, `text-muted`, `border-line`, `text-accent`). Light and dark mode must both work.
5. Every page and data widget has loading, empty and error states.
6. Works at 360 px width (phone) and 1280 px (laptop). Sidebar → bottom tab bar under `md`.
7. Accessibility: every control is reachable by keyboard, has a visible focus ring and a label;
   icons-only buttons have `aria-label`.
8. Follow [docs/frontend-design.md](docs/frontend-design.md) and the design skills (section 9).

## 8. Workflow: branches, commits, PRs, logbook

- Branch: `<member>/<use-case-id>-<short-name>`, e.g. `m2/sch-04-generate-plan`. Never commit to `main`.
- Commit message: `<area>(<USE-CASE-ID>): <what changed>`, e.g. `planner(SCH-04): fill free slots by score`.
- One PR = one use case (or one schema change). PR description uses the template in
  `.github/pull_request_template.md`.
- Before opening a PR: `ruff check .`, `pytest`, and (frontend) `npm run lint && npm run build` all pass.
- **Every work session that changes the repo adds one row to [LOGBOOK.md](LOGBOOK.md)**: week,
  who, which AI tool, what, which files, how it was verified. AI tools: write the row for the human
  you are working for; ask them their name if you don't know it.
- **Weeks in the logbook are counted from the project start, Sunday 2026-10-25,** in 7-day blocks
  (Sunday to Saturday) and written as words: First (25–31 Oct), Second (1–7 Nov), Third (8–14 Nov),
  Fourth (15–21 Nov), Fifth (22–28 Nov), and so on. Never write the course's week numbers there.
  The table and the formula are at the top of LOGBOOK.md.
- New logbook rows go **only at the bottom of the Entries table**; never put headings, notes or
  other tables between rows, and write `\|` for a `|` inside a cell. Weekly summaries and
  allocations go in the "Weekly plans and summaries" section at the end of the file.
- Important design decisions → a short ADR in `docs/decisions/NNNN-title.md`.
- A use case is "done" only when: code + tests + docs/api.md updated + LOGBOOK row + (if UI)
  both languages and both themes checked.
- **Frozen tests** live in `tests/<area>/test_frozen_*.py`. A frozen test for a bug that is not
  fixed yet is marked `xfail(strict=True)` until the fix lands; the fix PR removes the mark. No AI
  tool or agent changes a frozen test in any other way. Only the lead may allow it, and the reason
  goes in the LOGBOOK row (decided 2026-11-27).
- **Sub-agents** run from the lead's Claude session, each in its own git worktree, one branch per
  use case; nothing they write is merged without the lead. Their working docs and the handoff
  board are in `docs/agents/`.

## 9. Design skills (frontend only)

Since 2026-11-27 `ui-ux-pro-max` is the design guide for the whole UI
([ADR 0017](docs/decisions/0017-penguin-aquarium-theme.md)). It is installed only on the lead's
machine, so every decision it leads to is written into
[docs/frontend-design.md](docs/frontend-design.md); without the skill, follow that file. The other
three skills live in `.claude/skills/`. Claude Code loads them automatically; other tools must
open and follow the `SKILL.md` file themselves.

| Skill | Role | When |
|---|---|---|
| `ui-ux-pro-max` (lead's machine) | **sets the look**: the design guide for every page and component (accessibility, interaction, layout, colour, charts, motion rules) | while designing a page or component |
| `taste-skill/` | **art direction** under ui-ux-pro-max: the landing page and a page's composition | while composing the landing page or a page layout |
| `emil-design-eng/` | **handles the feel**: animation, interaction polish, micro-details | while building interactions |
| `web-design-guidelines/` | **review pass** against Vercel's Web Interface Guidelines | only after a page is built, before the PR; never while designing |

The project-specific decisions (tokens, fonts, motion durations) are fixed in
[docs/frontend-design.md](docs/frontend-design.md). Skills guide *how*; that file is *what*.
Don't change the tokens there without the lead.

## 10. Security and privacy (R7)

- Never commit `.env`, API keys, real student data, or anything in `data/`.
- Passwords: bcrypt. Session token: random, stored only as SHA-256 hash, sent as an httpOnly cookie.
- Validate every input with schemas; file uploads: check extension **and** size **and** quota.
- Log refusals, off-topic requests and injection flags to `SafetyEvent` (red-team evidence).
- Deleting a user/file/chat deletes its chunks, logs and index entries.

## 11. What AI tools must NOT do

- Invent use cases, fields, endpoints, libraries or file paths that are not in this repo or docs.
- Rewrite or reformat files outside the task.
- Change `schemas.py`, `AGENTS.md`, `docs/frontend-design.md` tokens, or the stack, inside a feature PR.
- Fake evaluation numbers. Every metric must come from running `eval/run_eval.py` or tests.
- Edit, skip or delete a frozen test (`tests/<area>/test_frozen_*.py`) without the lead's OK (section 8).
- Mark something done without running the tests.
