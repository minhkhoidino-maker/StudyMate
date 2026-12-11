# BEACON — where the v2 rebuild is right now

> Read `docs/v2/INSTRUCTIONS.md` first. Update this file at every checkpoint and hand-off.
> Plan: `docs/v2/07 Build/v2 build plan.md` · Decisions: `docs/v2/06 Decisions/Decisions 2026-12-11.md`

## Now
| | |
|---|---|
| **Baton** | Khôi — Claude Code (Opus 5.5) — continuing with WP04 |
| **Branch** | `v2` (from `main` `e98fbb3`) |
| **Last checkpoint** | WP03 done — `c611fe9` — 2026-12-11 |
| **WP in progress** | WP04 Assets (doing) |
| **Deadline** | 2026-12-12 22:00 |
| **On the timeline?** | yes (target: WP01–03 done by 2026-12-11 20:00) |

## WP in progress: checklist
WP04 — Assets (plan section 4, WP04). Spec: `docs/v2/02 Core objects/Asset.md`
- [ ] Read first: `src/books/service.py` (S2 `get_book_for`, card), `src/models/schemas.py` v2.0 asset section (`AssetContent` union, `AssetCreate/Update`, `AssetVersion`, `AssetLink`), `docs/api.md` "Books (v2)"
- [ ] Seam **S1** `asset_text(asset) -> str` in `src/books/service.py`: plain text of any format (text: markdown; quiz: Q + A lines; comparison: titles + details; flash cards: front — back; image: ocr_text + diagram lines; video: url/title; links: titles + urls)
- [ ] Seam **S3** `create_asset(db, user, book_id, data: AssetCreate, created_by="user", source=None) -> AssetRow`: needs "edit" on the Book; `protected=None` → Book's `protected_default`; writes AssetVersion v1; calls `progress.stars.award` stub (seam S8: a function that returns None until WP09) and `measure` stub (S4: none until WP06)
- [ ] Endpoints under `/books/{book_id}/assets` (list, create) and `/assets/{id}` (get, patch, delete → trash, restore): every write saves a version (`changed_by` user), `version` +1; trashed asset 404
- [ ] Versions: `GET /assets/{id}/versions`, `POST /assets/{id}/versions/{v}/restore` (restore = a new version); lazy job purges versions older than 30 days (keep the latest)
- [ ] Arrows: `POST /books/{id}/links` (AssetLinkCreate; both assets in that Book else 404/422), `GET /books/{id}/links`, `DELETE /links/{id}`
- [ ] Copy to another Book: `POST /assets/{id}/copy {book_id}` (one Book per asset; copy = new asset, `created_by` kept, source points to the original)
- [ ] AI column: `POST /assets/{id}/ai-notes/{note_id}/accept` moves the note into the content as a new version (text: appended paragraph; other formats: 422 unless text) — notes themselves are written by AI in later WPs
- [ ] Session note: `POST /sessions/{id}/note {text}` → Text box asset (`created_by=schedule`, source.session_id) in the session's Book or the task's linked Book, else 422 (only when the student presses it)
- [ ] Web link → Links asset (`POST /books/{id}/assets/link {url}`); Anki/Quizlet CSV → flash cards (`POST /books/{id}/assets/import-csv`, term,definition per line; tab or comma)
- [ ] Tests `tests/books/test_assets_api.py` (every format round-trip, version on edit + restore, links validation, copy, accept note, session note, CSV import, 404 for other user, trash); `docs/api.md`
- [ ] Commit, push, WP04 → done, WP05 → doing with its checklist

## Work packages
| WP | What | Status | Commit | Notes |
|---|---|---|---|---|
| 00 | Repo checkpoint: vault, plan, beacon, instructions, ADR 0020 | done | `ef85d64` | |
| 01 | Schema v2 | done | `f85d5eb` | `MasteryState` = the vault's TopicMastery (name clash); v2.0 in schema-changelog |
| 02 | AI referee + No-AI + Claude default + lazy jobs | done | `f4dc53e` | No-AI = `src/ai/mode.py` + `DisabledClient`; jobs run from GET /notifications |
| 03 | Books + Courses | done | `c611fe9` | `src/books/`; timetable import → Courses NOT built (see Questions) |
| 04 | Assets | doing | | |
| 05 | File → Book + web course → Book | todo | | |
| 06 | A01 measure + A10 blend + A21 part 1 | todo | | |
| 07 | Answer pipeline: A16 + A21 part 2 + A08 | todo | | Khoa: push `m4/exm-20-bkt-elo` first if it exists |
| 08 | A07 questions + exams from Books + A09 | todo | | |
| 09 | A15 stars + A04 milestones | todo | | |
| 10 | Planner part 1 | todo | | |
| 11 | Planner part 2 | todo | | |
| 12 | A06 task link + A22 study time + A18 progress | todo | | |
| 13 | A02 organize + A19 retrieval | todo | | |
| 14 | Lecture module | todo | | |
| 15 | Quiz game (FSRS) | todo | | Khoa: push `m4/schema-flashcards`, `m4/exm-14-fsrs` first if they exist |
| 16 | Butler | todo | | |
| 17 | Sharing | todo | | |
| 18 | Live co-editing (soft lock + CRDT) | todo | | |
| 19 | OCR (PaddleOCR + VietOCR) | todo | | |
| 20 | A23 notifications + removals | todo | | show the removal list to the human first |
| 21 | Benchmarks, reports, final PR | todo | | |

Status values: `todo` · `doing` · `done` · `blocked (why)` · `WIP-red (why)`.

## Seams status (plan section 7)
| Seam | Status |
|---|---|
| S1 `asset_text` | stub |
| S2 `get_book_for` | done, owner-only (roles in WP17) |
| S3 `create_asset` | — |
| S4 `measure` | stub |
| S5 `schedulable_work` | — |
| S6 `referee.review` | done (`src/referee`) |
| S7 `record_answer` | — |
| S8 `stars.award` | stub |
| S9 `weak_topics` | — |
| S10 `replan` | stub |
| S11 butler catalogue | — |

## Questions asked and answers (newest last)
| When | Who asked | Question | Answer |
|---|---|---|---|
| 2026-12-11 | Khôi's AI (WP03) | The vault says "importing the class timetable also creates the Courses it names", but the code has **no timetable import** (only the free-time grid, where a class slot's `label` is a room or note, not a Course name). Build a CSV/form timetable import that creates Courses, and in which WP? | open — ask the lead |

## Hand-off log (newest last)
| When | From | To | WP + checklist position | Last commit | Tests | Exact next step | Traps |
|---|---|---|---|---|---|---|---|
| 2026-12-11 | Khôi (Claude Code, planning session) | next runner | WP00 done; WP01 not started | `ef85d64` | not run on `v2` yet | WP01 checklist, first item: run the baseline | old Khoa branches (`m4/exm-20-bkt-elo`, `m4/schema-flashcards`, `m4/exm-14-fsrs`, `m4/cht-01-offline-extract`) are not on GitHub; the frontend is frozen, do not run its build |
| 2026-12-11 15:00 | Khôi (Claude Code) | (same runner, continues) | WP01 done; WP02 started | `f85d5eb` | full suite green before and after WP01 (~1340 passed, 5 skipped); ruff clean | WP02 checklist | local SQLite made by init_db: delete data/studymate.db or `alembic stamp bebb83125cdf` + `alembic upgrade head` (3 columns became nullable); `alembic heads` needs PYTHONPATH=. ; the schema is `MasteryState` (TopicMastery name was taken) |
| 2026-12-11 15:05 | Khôi (Claude Code) | next runner | WP02 done; WP03 checklist written, not started | `f4dc53e` | full suite green after WP02 (~1360 passed, 5 skipped); ruff clean | WP03 checklist, first item: read courses/library routers | LLM_PROVIDER now defaults to anthropic,gemini: without keys every AI call fails and features use their algorithm path; put ANTHROPIC_API_KEY in .env for real AI (it also drives the hard tier). No-AI: `src/ai/mode.py`. Lazy jobs register with `@jobs.register` and run from GET /notifications |
| 2026-12-11 15:20 | Khôi (Claude Code) | (same runner, continues) | WP03 done; WP04 started | `c611fe9` | full suite green after WP03; ruff clean | WP04 checklist | Books reuse NOT_FOUND / VALIDATION_ERROR only (a frozen test requires every error code to be in docs/api.md); seam stubs: `src/progress/stars.py` (S8), `src/books/measure.py` (S4) |
