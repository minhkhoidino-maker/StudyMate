# BEACON — where the v2 rebuild is right now

> Read `docs/v2/INSTRUCTIONS.md` first. Update this file at every checkpoint and hand-off.
> Plan: `docs/v2/07 Build/v2 build plan.md` · Decisions: `docs/v2/06 Decisions/Decisions 2026-12-11.md`

## Now
| | |
|---|---|
| **Baton** | **Khôi** (Claude Code, Opus 5.5), from 2026-12-11 21:10, agreed with Khoa. Khoa takes it back only after agreeing in chat |
| **Branch** | `v2` (from `main` `e98fbb3`) |
| **Last checkpoint** | v9 studio file wired to the API, Lecture page included; React v7 UI deleted (UI09–UI17, ADR 0022) — 2026-12-12 |
| **WP in progress** | Khoa: v9 UI wiring (ADR 0022) done. Left: the rows of `docs/v2/07 Build/UI v9 not wired.md`, then reopen the `v2` → `main` PR |
| **Deadline** | 2026-12-12 22:00 |
| **On the timeline?** | ahead: WP01–19 done by 00:30 on 12-12 (target 18–21 by 21:00) |

## WP in progress: checklist
All backend work packages are done. Final PR #117 (`v2` → `main`) was opened and then **closed by the lead (2026-12-12 08:00), not merged**, to connect the new frontend first.

**Frontend (2026-12-12, ADR 0021):** built from the design team's prototype `studymate_ui_prototype.html`; where it differs from the agreed decisions the app follows the decisions (`docs/v2/07 Build/UI prototype conflicts.md`, 22 rows).

| UI | What | Commit |
|---|---|---|
| UI01 | tokens (light + warm dark), shell, ticker, bell, settings drawer, butler panel, Dashboard 3D shelf + widgets, Book spread, Add material | `70db83e` |
| UI02 | Courses (tabs, settings, timetable CSV) and Book whiteboard + asset studio (7 formats) | `e13f080` |
| UI03 | Schedule: Today, Calendar, focus timer, rest day, rescue, .ics, settings | `c83ddf9` |
| UI04 | Lecture module + Quiz game | `4dadda0` |
| UI05 | Exams: build, take, results, history | `20c0d9c` |
| UI06 | Progress, Account, full-page chat | `669d568` |
| UI07 | live merge of Text boxes (yjs ↔ pycrdt); star value from the server | `d37f95b` |

Not done yet (in the conflicts file): handwritten photo answers in exams (EXM-25), butler attachments, Lecture notes. Run: backend on :8000, then `npm --prefix frontend run dev`.

**v9 studio file (2026-12-12, ADR 0022, Khoa; Khôi agreed):** the design team's `studymate_studio_v9.html` is now `frontend/index.html`, unchanged except data hooks; `frontend/public/studio/api.js` (`window.SMApi`) loads and saves. The React port above (UI01–UI07) was deleted in UI17 once v9's Lecture page worked; it stays in git history. What is not wired: `docs/v2/07 Build/UI v9 not wired.md`.

| UI | What | Commit |
|---|---|---|
| UI09 | v9 file as the app entry, unchanged; React UI → `v7.html` | `d079077` |
| UI10 | sign-in, Dashboard, Courses, Book, Whiteboard (auto-save by snapshot) | `84ecb65` |
| UI11 | Schedule: week calendar from sessions, drags, mission buttons | `7faeaab` |
| UI12 | Exams: build on the server, take, grade, stars, mistakes | `0a2a2d9` |
| UI13 | Progress: real numbers in the daily and weekly tabs | `064f87b` |
| UI14 | Butler, bell, Account | `6349eff` |
| UI16 | Lecture: create from Books, lessons from assets, mark done, explain, unit quiz, cram, guided, Quiz game panel | `dca88ce` |
| UI17 | React v7 UI deleted (`v7.html`, `frontend/src/`, TS/oxlint/prettier configs, React-only scripts) | `a3b3124` |

UI19 (`8fbd1c1`): timetable import, AI course tab, source-file download, quiz session closed on leaving the Lecture page, saved score shown when fill-ins are hidden. UI20: `frontend/package.json` now has only `vite` (React, Tailwind plugin, test and lint packages removed). Left: the rows of `docs/v2/07 Build/UI v9 not wired.md` (image/code/Excel import: no file picker in v9; refine by AI and AI add note: no API; lecture scope switch; schedule cram; Progress ledgers and Exams sample text; no sign-out button). AGENTS.md §2 and §7 still describe the React frontend: the lead's file. Run: backend on :8000, then `npm --prefix frontend run dev`.

## Work packages
| WP | What | Status | Commit | Notes |
|---|---|---|---|---|
| 00 | Repo checkpoint: vault, plan, beacon, instructions, ADR 0020 | done | `ef85d64` | |
| 01 | Schema v2 | done | `f85d5eb` | `MasteryState` = the vault's TopicMastery (name clash); v2.0 in schema-changelog |
| 02 | AI referee + No-AI + Claude default + lazy jobs | done | `f4dc53e` | No-AI = `src/ai/mode.py` + `DisabledClient`; jobs run from GET /notifications |
| 03 | Books + Courses | done | `c611fe9` | `src/books/`; timetable import → Courses NOT built (see Questions) |
| 04 | Assets | done | `262037b` | `src/books/assets.py` + `assets_router.py` |
| 05 | File → Book + web course → Book | done | `cedd22f` | `src/books/` structure (read) → convert (cut) → upload (save); report `eval/v2/reports/A13.md` |
| 06 | A01 measure + A10 blend + A21 part 1 | done | `b0eccf3` | pure: `measure.py`, `blend.py`, `effort.py`; database: `measuring.py`; report `eval/v2/reports/A01.md` |
| 07 | Answer pipeline: A16 + A21 part 2 + A08 | done | `6c5b59b` | `src/practice/` (luck, mastery, answers, comparison), `src/progress/mastery.py`; report `eval/v2/reports/A08.md`. Left: `best_streak` still there (→ WP20, see Questions), AI check of A08 not built |
| 08 | A07 questions + exams from Books + A09 | done | `c27f9a5` | `src/exams/` generator, templates, difficulty, from_books; report `eval/v2/reports/A07.md`. `fallback.py` is now A07's cloze step. Left: AI's own opinion of the exam level (shadow) not built |
| 09 | A15 stars + A04 milestones | done | `af3ab8d` | `src/progress/` star_rules, milestones, stars; report `eval/v2/reports/A15.md`. `ASSET_K` is 10, not 1: A01 minutes are reading time. Farming with pasted notes and ticked missions still beats a normal student (not a focused one). Coins stay until WP20 |
| 10 | Planner part 1 | done | `43c0dce` | `src/planner/work.py` (what is planned, what moved), `scheduler.py` (where), `service.replan`; report `eval/v2/reports/A05.md`: the rules hold, but fewer deadlines are met until WP11 breaks rules. Left on purpose: `next_suggestion`, `/plans/{id}/accept`, the chat's plan card (see Questions) |
| 11 | Planner part 2 | done | `d6bd528` | rule breaking in `scheduler.py` (`_break_rules`, `deadline_risks`), new pure `lesson_hours.py`, `order.py`, `load.py`; described in `docs/planner.md`; report `eval/v2/reports/A05.md`: heavy load 91.2 % of the deadlines against 79.5 % before. Left: needs-review flag and timer starts (→ WP12); AI check only tested with the stub |
| 12 | A06 task link + A22 study time + A18 progress | done | `6233743` | `src/books/task_link.py`, `src/progress/study_time.py`, `daily.py`, `src/planner/timetable.py` (`POST /timetable`, not under /free-slots: a frozen test counts those rows). First plan = lazy job `planner.first_plan` (D21). Left: Quiz game minutes (WP15), A06 benchmark set (WP21), nightly re-measure with the new time factor |
| 13 | A02 organize + A19 retrieval | done | `ef5bfda` | `src/books/organize.py`, `src/retrieval/assets.py`; `GET /assets/search`; chat merges asset passages. Left: A02 benchmark (hand-labelled Books, WP21); AI check is shadow only |
| 14 | Lecture module | done | `7723a6f` | `src/lecture/` (pattern, service, router), `/lectures`, `/lessons/{id}`, `/units/{id}/quiz`. Old chat lesson mode NOT moved: it goes with the WP20 removals (its frozen tests untouched). Left: "next" arrows on the whiteboard, AI refining assets on copies, AI order check |
| 15 | Quiz game (FSRS) | done | `cd94260` | `src/practice/{fsrs,picker,quiz,quiz_router}.py`, `/quiz…`; due cards → review missions `cards:{book}`. Left: per-question timer is only a flag (the UI times it); quiz answers feed readiness through mastery only; AI help in making sessions not used (rules only) |
| 16 | Butler | done | `cbceddc` | `src/butler/` (catalogue S11, service, router), `/butler…`; graded work allowed (policy rewrite); frozen + eval changes per D14 / D23 listed in LOGBOOK row 201. Old chat cards (CHT-02) stay until WP20; CHT-10/11/12 removal moved to WP20. Left: AI-written plan descriptions (template now), suggestion on/off switch |
| 17 | Sharing | done | `416f362` | `src/books/sharing.py`; S2 with roles; `/books/{id}/members`, `/my-schedule`; hand-over on leave / account deletion. Left: invite accept / decline step (members are added at once), member avatars on the card |
| 18 | Live co-editing (soft lock + CRDT) | done | `116bfcf` | `src/books/live.py`, `live_router.py`: `WS /books/{id}/live`; new dependency pycrdt only. Left: state per process (one server); the Yjs client is the new UI's |
| 19 | OCR (PaddleOCR + VietOCR) | done | `f7a7bf1` | `src/books/ocr.py`; engines optional in `requirements-ocr.txt` (VietOCR with `--no-deps`, Paddle with `enable_mkldnn=False`); report `eval/v2/reports/A03.md`. Left: real photos / handwriting set; scanned PDF pages are not OCR'd yet (only picture assets) |
| 20 | A23 notifications + removals | done | `9a6856a`, `041b9dc`, `ee795d2`, (this) | D24 / D25 / D26; backend only — the frozen frontend still calls removed routes until the new UI |
| 21 | Benchmarks, reports, final PR | done | (this) | `eval/v2/reports/small_benchmarks.md`, `docs/openapi.json`; weak results kept as they are (A02 recall, A06 coverage, A23) |

Status values: `todo` · `doing` · `done` · `blocked (why)` · `WIP-red (why)`.

## Seams status (plan section 7)
| Seam | Status |
|---|---|
| S1 `asset_text` | done (`src/books/assets.py`) |
| S2 `get_book_for` | done with roles (WP17): view / edit / owner |
| S3 `create_asset` | done (`src/books/assets.py`) |
| S4 `measure` | done (`src/books/measure.py`, with the student's data: `measuring.measure_asset`) |
| S5 `schedulable_work` | done (`src/books/service.py`); lessons come in WP14 |
| S6 `referee.review` | done (`src/referee`) |
| S7 `record_answer` | done (`src/practice/answers.py`); exams and comparisons use it, pass `commit=False` inside a bigger change |
| S8 `stars.award` | done (`src/progress/stars.py`) |
| S9 `weak_topics` | done (`src/progress/mastery.py`); the planner uses it for reviews (WP11); the old name-based weak topics stay for the dashboard and the weak-topic exam until WP12 |
| S10 `replan` | done (`src/planner/service.py`): `replan(db, user, PlanReason.x, start="tomorrow")` after your commit; None when there is no plan yet. After a change to a Book call `books.service.follow_plan` |
| S11 butler catalogue | done (`src/butler/catalogue.py`): `register(Action(name, args, dry_run, apply, undo, describe))` |

## Questions asked and answers (newest last)
| When | Who asked | Question | Answer |
|---|---|---|---|
| 2026-12-11 | Khôi's AI (WP03) | The vault says "importing the class timetable also creates the Courses it names", but the code has **no timetable import** (only the free-time grid, where a class slot's `label` is a room or note, not a Course name). Build a CSV/form timetable import that creates Courses, and in which WP? | **Lead (2026-12-11): build it in WP12.** Added to the plan's WP12 section |
| 2026-12-11 | Khoa's AI (WP05) | The A13 diagram says a file added to a Book makes "one asset", Q1 says the dialog creates an Asset. A long file as one asset breaks `PIECE_MAX`, so `into_book` makes one asset per piece. OK? | **Khoa (2026-12-11), passing on Khôi's answer: split a long file into several assets.** Already built that way |
| 2026-12-11 | Khoa's AI (WP05) | Khoa wants to keep the schedule's plan preview ("plan changed" bar); ADR 0020 / R44 remove it. Which one wins? | **Khoa (2026-12-11): follow the v2 plan** — the preview is removed (R44), replans are automatic and say what moved; drag, lock and the free-time grid stay |
| 2026-12-11 | Khoa | Reuse the code of the old m2/m4 branches (BKT, flash cards, FSRS …) in v2? | No: v2 code is written new from the vault, to avoid conflicts. The "push old branches first" notes of WP07 / WP15 no longer apply |
| 2026-12-11 | Khoa's AI (WP06) | A21 says an asset that does not fit its Book's topic earns no stars. A new topic in a Book looks the same, so it would punish real work. Built as a note only (`off_topic`), stars stay. OK? | **Lead (2026-12-11 21:10, D19): yes, a note only, stars stay** |
| 2026-12-11 | Khoa's AI (WP07) | The plan removes `best_streak` in WP07, but the frozen result page still shows it and would print an empty number. Remove it with the other removals in WP20 instead? | **Lead (D20): yes, remove in WP20** |
| 2026-12-11 | Khoa's AI (WP10) | The plan removes `next_suggestion` (`GET /dashboard/next`) and the accept route now, but two frozen tests that ADR 0020 does **not** list use them (`test_frozen_archived_courses.py`, `test_frozen_chat_action_cards.py`). May they change, or do both go in WP20? | **Lead (D20): keep both until WP20**; the tests stay as they are now |
| 2026-12-11 | Khoa's AI (WP10) | R44 says "all replans are automatic". Should the **first** plan also appear on its own when the student adds a first task? Built: no, the first plan is made by the button; then everything is automatic | **Lead (D21): yes, the first task makes the first plan on its own** → built in WP12 |
| 2026-12-11 | Khoa's AI (WP10) | With the decided numbers (20 % spare room, replans from tomorrow) fewer deadlines are met than with the old planner: 94.6 % against 96.9 % at a normal load, 71.7 % against 79.5 % at a heavy one (simulated students). WP11 should win this back. If it does not, lower the spare room or let a missed mission use today? | **Closed by WP11:** breaking rules wins it back (simulated, seed 1): 96.9 % against 96.9 % at a normal load, 91.2 % against 79.5 % at a heavy one. The numbers stay as decided |
| 2026-12-11 | Khoa's AI (WP11) | Nearly all of the gain at a heavy load comes from one rule: days of up to 8 h instead of the student's own maximum. Spec R11 / R52 say so and the student is told and can refuse it. OK that it happens without asking first? | **Lead (D22): OK as the spec says** (told, can refuse) |

## Hand-off log (newest last)
| When | From | To | WP + checklist position | Last commit | Tests | Exact next step | Traps |
|---|---|---|---|---|---|---|---|
| 2026-12-11 | Khôi (Claude Code, planning session) | next runner | WP00 done; WP01 not started | `ef85d64` | not run on `v2` yet | WP01 checklist, first item: run the baseline | old Khoa branches (`m4/exm-20-bkt-elo`, `m4/schema-flashcards`, `m4/exm-14-fsrs`, `m4/cht-01-offline-extract`) are not on GitHub; the frontend is frozen, do not run its build |
| 2026-12-11 15:00 | Khôi (Claude Code) | (same runner, continues) | WP01 done; WP02 started | `f85d5eb` | full suite green before and after WP01 (~1340 passed, 5 skipped); ruff clean | WP02 checklist | local SQLite made by init_db: delete data/studymate.db or `alembic stamp bebb83125cdf` + `alembic upgrade head` (3 columns became nullable); `alembic heads` needs PYTHONPATH=. ; the schema is `MasteryState` (TopicMastery name was taken) |
| 2026-12-11 15:05 | Khôi (Claude Code) | next runner | WP02 done; WP03 checklist written, not started | `f4dc53e` | full suite green after WP02 (~1360 passed, 5 skipped); ruff clean | WP03 checklist, first item: read courses/library routers | LLM_PROVIDER now defaults to anthropic,gemini: without keys every AI call fails and features use their algorithm path; put ANTHROPIC_API_KEY in .env for real AI (it also drives the hard tier). No-AI: `src/ai/mode.py`. Lazy jobs register with `@jobs.register` and run from GET /notifications |
| 2026-12-11 15:20 | Khôi (Claude Code) | (same runner, continues) | WP03 done; WP04 started | `c611fe9` | full suite green after WP03; ruff clean | WP04 checklist | Books reuse NOT_FOUND / VALIDATION_ERROR only (a frozen test requires every error code to be in docs/api.md); seam stubs: `src/progress/stars.py` (S8), `src/books/measure.py` (S4) |
| 2026-12-11 15:35 | Khôi (Claude Code) | next runner | WP04 done; WP05 checklist written, not started | `262037b` | full suite green after WP04; ruff clean | WP05 checklist, first item: read src/library/parsing.py | create_asset accepts enum or plain string for created_by / changed_by; asset measure stays empty until WP06 (card shows 0 min); stars.award is called on create/grow but gives nothing until WP09; open question about the timetable import is still in Questions |
| 2026-12-11 15:40 | Khôi (Claude Code) | **Khoa** | WP05 not started; checklist ready | (this commit) | full suite green at `511857e` | Khoa: `git fetch origin` → `git switch v2` → `git pull`, then give `docs/v2/INSTRUCTIONS.md` to your AI; start the WP05 checklist | push your old branches `m4/exm-20-bkt-elo`, `m4/schema-flashcards`, `m4/exm-14-fsrs` if they exist (needed in WP07 / WP15); put the team `ANTHROPIC_API_KEY` in your own `.env` (never commit it); delete an old `data/studymate.db` or run `alembic stamp bebb83125cdf` + `alembic upgrade head` |
| 2026-12-11 16:25 | Khoa (Claude Code) | next runner (Khoa after the limit resets, or Khôi) | WP05 done; WP06 checklist written, not started | `cedd22f` | full suite green after WP05 (1461 passed, 5 skipped, 11 min); ruff clean | WP06 checklist, first item: read `src/books/measure.py` and its caller | run `pip install -r requirements.txt` (openpyxl is new); the parser now lives in `src/books/parsing.py`; the chat card still saves the web course to the Library until the new UI calls `POST /books/from-course`; uploads convert inside the request (about 10 s for a 21-page PDF full of pictures) |
| 2026-12-11 16:50 | Khoa (Claude Code) | next runner (Khoa after 17:00, or Khôi) | WP06 done; WP07 checklist written, not started | `b0eccf3` | full suite green after WP06 (1496 passed, 5 skipped, 11 min); ruff clean | WP07 checklist, first item: read `src/exams/grading.py` and `mastery.py` | `stars.award` now gets `effort_factor` (WP09 must multiply by it); confidence of A01 stays at 0.5 or less until WP12 gives real study time: pass it to `measure(time_factor=, timed=)` there; the editor should send `editing_seconds` |
| 2026-12-11 17:20 | Khoa (Claude Code) | (same runner, continues) | WP07 done; WP08 started | `6c5b59b` | Full pytest with the stub: 1518 passed, 5 skipped | WP08 checklist | a question without a source asset is logged but changes no mastery; `sure` still works next to the new `certainty`; the frozen weak-topics test was not changed |
| 2026-12-11 17:35 | Khoa (Claude Code) | (same runner, continues) | WP08 done; WP09 started | `c27f9a5` | Full pytest with the stub: 1539 passed, 5 skipped; ruff clean | WP09 checklist | exams from Library files keep the old AI-first way; `Source.file_id` can be null now (asset sources) |
| 2026-12-11 17:57 | Khoa (Claude Code) | Khoa, new chat (Claude Code) | WP09 done; WP10 not started | `af3ab8d` | Full pytest with the stub: 1552 passed, 5 skipped; ruff clean; migration up / down / up on a temporary SQLite file | WP10 checklist | WP07–09 are committed locally, **not pushed**: each push needs Khoa's word. Full pytest takes 12 minutes, run it in the background. Run `python -m ruff check .` before `git commit`, not chained with a second commit |
| 2026-12-11 19:15 | Khoa (Claude Code) | next runner | WP10 done; WP11 checklist written, not started | `43c0dce` | Full pytest with the stub: 1600 passed, 5 skipped; ruff clean; migration up / down / up on a temporary SQLite file | WP11 checklist, first item: read `_Attempt` and `plan_work` in `src/planner/scheduler.py` | WP10 is committed locally, **not pushed** (WP01–09 are on GitHub): each push needs Khoa's word. A replan commits: call it after your own commit. `POST /plans/generate` saves at once, the frozen frontend still shows its preview and then calls accept, which is harmless. Chat cannot name Book missions yet (WP16). `unlink` and `asset_ids` of a task are still not handled (WP12) |
| 2026-12-11 20:03 | Khoa (Claude Code) | next runner | WP11 done; WP12 checklist written, not started | `d6bd528` | Full pytest with the stub: 1714 passed, 5 skipped; ruff clean; migration up / down / up on a temporary SQLite file | WP12 checklist, first item: read `src/planner/quick_add.py` and `docs/v2/04 Algorithms/A06` | WP10 and WP11 are committed locally, **not pushed**: each push needs Khoa's word. An old local database needs `alembic upgrade head` (v2.9, v2.10). In a test an overloaded plan now breaks rules: pass `refused_rules=list(PlanRule)` to keep them. Do not run `ruff format` on all of `src`: some old files are not formatted. Any route that changes a task, slot or Book must still call `replan` after its commit |
| 2026-12-11 21:10 | Khoa (Claude Code) | **Khôi** (Claude Code) | WP12 not started; checklist ready | `b48aa3f` | green at `d6bd528` (1714 passed, 5 skipped) | Khôi's AI: WP12 checklist, first item | lead answered the open questions (D19–D22); D21 adds a checklist item |
| 2026-12-11 21:45 | Khôi (Claude Code) | (same runner, continues) | WP12 done; WP13 started | `6233743` | Full pytest with the stub: 1753 passed, 5 skipped; ruff clean; migration up / down / up | WP13 checklist, first item | old local database: `alembic upgrade head` (v2.11). The first plan is made by the lazy job at the next GET /notifications, not inside POST /tasks. Asset search lives in `src/retrieval/assets.py` (draft) |
| 2026-12-11 21:50 | Khôi (Claude Code) | (same runner, continues) | WP13 done; WP14 started | `ef5bfda` | Full pytest with the stub: 1769 passed, 5 skipped; ruff clean | WP14 checklist, first item | every asset save now re-indexes its passages (`_save_version` → `index_asset`); a new asset gets suggested arrows; `board.undo` is stored in the Book's JSON and never returned |
| 2026-12-11 21:55 | Khôi (Claude Code) | (same runner, continues) | WP14 done; WP15 started | `7723a6f` | Full pytest with the stub: 1783 passed, 5 skipped; ruff clean | WP15 checklist, first item | `schedulable_work` now ends with `lecture.service.as_work` (a scheduled lecture replaces its Books' work item); the lecture rebuild is a lazy job |
| 2026-12-11 22:05 | Khôi (Claude Code) | next runner | WP15 done; WP16 checklist written, not started | `cd94260` | Full pytest with the stub: 1793 passed, 5 skipped; ruff clean | WP16 checklist, first item: read `src/chat/`, `src/orchestrator/`, `src/planner/chat_actions.py` | WP16 touches many frozen chat tests: change only those ADR 0020 lists. New since WP12: lazy jobs `planner.first_plan`, `a06_retry`, `a18_*`, `a02_ai_check`, `a19_index`, `lecture.rebuild`, `quiz.prepare` |
| 2026-12-11 23:30 | Khôi (Claude Code) | (same runner, continues) | WP16 done; WP17 started | `cbceddc` | Full pytest with the stub: 1809 passed, 5 skipped; ruff clean | WP17 checklist, first item | graded work is no longer declined anywhere (only live-exam cheating); `src/books/sharing.py` is an uncommitted draft whose two error codes break the frozen error-code test until documented |
| 2026-12-11 23:45 | Khôi (Claude Code) | next runner | WP17 done; WP18 checklist written, not started | `416f362` | Full pytest with the stub: 1817 passed, 5 skipped; ruff clean | WP18 checklist, first item: try installing `pycrdt` | to see a member's Books use `sharing.visible_book_ids(user)`; `get_book_for(..., need)` is the only role check |
| 2026-12-12 00:05 | Khôi (Claude Code) | next runner | WP18 done; WP19 checklist written, not started | `116bfcf` | Full pytest with the stub: 1822 passed, 5 skipped; ruff clean | WP19 checklist, first item | run `pip install -r requirements.txt` (pycrdt is new); `tests/conftest.py` resets the live rooms; a REST edit of a locked asset is 409 ASSET_LOCKED |
| 2026-12-12 00:30 | Khôi (Claude Code) | next runner | WP19 done; WP20 waits for the lead's OK on the removal list | `f7a7bf1` | Full pytest at 00:24: 1833 passed, 5 skipped, 1 failed = Phong's `test_create_and_delete_session`, which fails 00:00–07:00 Vietnam time on any code ("tomorrow" in UTC) | WP20 checklist, first item: ask Khôi to approve the removal list | OCR engines are optional: `pip install -r requirements-ocr.txt` then `pip install --no-deps vietocr==0.3.13`; tests never load them (`ocr.use_engines({})` in conftest) |
| 2026-12-12 07:55 | Khôi (Claude Code) | (same runner, continues) | WP20 done; WP21 started | (this commit) | Full pytest with the stub: 1749 passed, 5 skipped; ruff clean | WP21 checklist, first item | run `alembic upgrade head` (two migrations drop tables); the old React frontend calls routes that are gone |
| 2026-12-12 08:00 | Khôi (Claude Code) | lead (review) | WP21 done; all WPs done | (this commit) | Full pytest with the stub: 1749 passed, 5 skipped; ruff clean | the lead reviews the final PR | the old React frontend calls removed routes until the new UI; run `alembic upgrade head` |
| 2026-12-12 | Khôi (Claude Code) | lead (review) | v2 frontend UI01–UI07 from the design prototype | UI07 `d37f95b` | `npm run build` passes; every page checked in the browser against a local backend (stub AI) | the lead reviews the UI; reopen PR #117 | old v1 pages removed (git history); `alembic upgrade head` still needed on old databases |
