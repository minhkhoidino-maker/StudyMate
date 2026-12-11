# BEACON — where the v2 rebuild is right now

> Read `docs/v2/INSTRUCTIONS.md` first. Update this file at every checkpoint and hand-off.
> Plan: `docs/v2/07 Build/v2 build plan.md` · Decisions: `docs/v2/06 Decisions/Decisions 2026-12-11.md`

## Now
| | |
|---|---|
| **Baton** | free — waiting for the next runner (Khôi or Khoa) |
| **Branch** | `v2` (from `main` `e98fbb3`) |
| **Last checkpoint** | WP02 done — `f4dc53e` — 2026-12-11 |
| **WP in progress** | WP03 Books + Courses (not started) |
| **Deadline** | 2026-12-12 22:00 |
| **On the timeline?** | yes (target: WP01–03 done by 2026-12-11 20:00) |

## WP in progress: checklist
WP03 — Books + Courses (plan section 4, WP03). Spec: `docs/v2/02 Core objects/Book.md`
- [ ] Read first: `src/courses/router.py` (+ how Course rows are owned), `src/library/router.py` / `service.py` (the `owned_file` / 404 pattern to copy), `src/core/errors.py`, `docs/api.md` Courses section
- [ ] `src/books/__init__.py`, `service.py`, `router.py`; mount the router in `src/main.py` (one line)
- [ ] Seam **S2** `get_book_for(db, user, book_id, need="view"|"edit"|"owner")` — owner-only for now (roles come in WP17); trashed Books → 404 except for restore; another user's Book → `404 NOT_FOUND`
- [ ] "Unsorted" Course: `unsorted_course(db, user)` creates it on demand (`CourseRow.unsorted = True`, code "UNS"); `BookCreate.course_id = None` → it; a course_id of another user → 404
- [ ] Endpoints: `POST /books`, `GET /books` (filters: `course_id`, `status`, `include_deleted=false`; sorted by deadline then created), `GET /books/{id}`, `PATCH /books/{id}`, `DELETE /books/{id}` (→ trash: `deleted_at`), `POST /books/{id}/restore`, `POST /books/{id}/done` (status done, `finished_at`), `GET /books/{id}/card` → card summary (new schema `BookCard` in a `schema:` commit: assets count, minutes left from asset measures (0 until WP06), stars total, linked tasks count, % assets done, scheduled, members count)
- [ ] Status rule: deadline passed and not done → `late` (computed on read and stored; late never changes stars); done/late Books stay editable
- [ ] Archived Course → its Books hidden from `GET /books` unless `include_archived=true`, never scheduled
- [ ] Lazy job (WP02 `src/core/jobs.py`): purge Books in the trash for more than 30 days (`every=timedelta(hours=6)`), deleting their assets (cascade)
- [ ] Tests `tests/books/test_books_api.py`: create with/without course, Unsorted reused, 404 for other user, trash + restore + purge job, done/late, card numbers, archived course hidden, validation (naive deadline 422)
- [ ] `docs/api.md` new "Books (v2)" section; error codes used listed; LOGBOOK row at hand-off
- [ ] Commit, push, WP03 → done, WP04 → doing with its checklist

## Work packages
| WP | What | Status | Commit | Notes |
|---|---|---|---|---|
| 00 | Repo checkpoint: vault, plan, beacon, instructions, ADR 0020 | done | `ef85d64` | |
| 01 | Schema v2 | done | `f85d5eb` | `MasteryState` = the vault's TopicMastery (name clash); v2.0 in schema-changelog |
| 02 | AI referee + No-AI + Claude default + lazy jobs | done | `f4dc53e` | No-AI = `src/ai/mode.py` + `DisabledClient`; jobs run from GET /notifications |
| 03 | Books + Courses | doing | | |
| 04 | Assets | todo | | |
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
| S2 `get_book_for` | — |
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

## Hand-off log (newest last)
| When | From | To | WP + checklist position | Last commit | Tests | Exact next step | Traps |
|---|---|---|---|---|---|---|---|
| 2026-12-11 | Khôi (Claude Code, planning session) | next runner | WP00 done; WP01 not started | `ef85d64` | not run on `v2` yet | WP01 checklist, first item: run the baseline | old Khoa branches (`m4/exm-20-bkt-elo`, `m4/schema-flashcards`, `m4/exm-14-fsrs`, `m4/cht-01-offline-extract`) are not on GitHub; the frontend is frozen, do not run its build |
| 2026-12-11 15:00 | Khôi (Claude Code) | (same runner, continues) | WP01 done; WP02 started | `f85d5eb` | full suite green before and after WP01 (~1340 passed, 5 skipped); ruff clean | WP02 checklist | local SQLite made by init_db: delete data/studymate.db or `alembic stamp bebb83125cdf` + `alembic upgrade head` (3 columns became nullable); `alembic heads` needs PYTHONPATH=. ; the schema is `MasteryState` (TopicMastery name was taken) |
| 2026-12-11 15:05 | Khôi (Claude Code) | next runner | WP02 done; WP03 checklist written, not started | `f4dc53e` | full suite green after WP02 (~1360 passed, 5 skipped); ruff clean | WP03 checklist, first item: read courses/library routers | LLM_PROVIDER now defaults to anthropic,gemini: without keys every AI call fails and features use their algorithm path; put ANTHROPIC_API_KEY in .env for real AI (it also drives the hard tier). No-AI: `src/ai/mode.py`. Lazy jobs register with `@jobs.register` and run from GET /notifications |
