# BEACON — where the v2 rebuild is right now

> Read `docs/v2/INSTRUCTIONS.md` first. Update this file at every checkpoint and hand-off.
> Plan: `docs/v2/07 Build/v2 build plan.md` · Decisions: `docs/v2/06 Decisions/Decisions 2026-12-11.md`

## Now
| | |
|---|---|
| **Baton** | free — waiting for the first runner |
| **Branch** | `v2` (from `main` `e98fbb3`) |
| **Last checkpoint** | WP00 — repo checkpoint (this commit) — 2026-12-11 |
| **WP in progress** | WP01 Schema v2 (not started) |
| **Deadline** | 2026-12-12 22:00 |
| **On the timeline?** | yes (target: WP01–03 done by 2026-12-11 20:00) |

## WP in progress: checklist
WP01 — Schema v2 (plan section 4, WP01)
- [ ] Baseline: run `pytest -q` and `ruff check .` on `v2` before any change; write the numbers in the hand-off log
- [ ] Pydantic shapes in `src/models/schemas.py`: Book, BookMember, Asset (+ per-format content models), AssetVersion, AssetLink, StarEvent, AnswerLog, TopicMastery (key = user + source asset), RefereeLog, ButlerAction, StudyTimeEvent, Lecture, LectureUnit, LectureLesson, QuizSession, ReviewCard; `Question.asset_id`; `StoredFile.book_id`; account `ai_mode`
- [ ] Matching `*Row` classes in `src/models/tables.py`
- [ ] One Alembic migration on the current head; `alembic upgrade head` on an empty SQLite DB works
- [ ] `docs/schema-changelog.md`: v2.0 entry
- [ ] Round-trip tests in `tests/models/` (create → read → `model_validate`) for every new table
- [ ] `pytest -q` green (except tests the ADR 0020 list allows to change), `ruff check .` clean
- [ ] Commit, push, WP01 → done, WP02 → doing with its checklist

## Work packages
| WP | What | Status | Commit | Notes |
|---|---|---|---|---|
| 00 | Repo checkpoint: vault, plan, beacon, instructions, ADR 0020 | done | (this commit) | |
| 01 | Schema v2 | todo | | |
| 02 | AI referee + No-AI + Claude default + lazy jobs | todo | | |
| 03 | Books + Courses | todo | | |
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
| S6 `referee.review` | — |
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
| 2026-12-11 | Khôi (Claude Code, planning session) | next runner | WP00 done; WP01 not started | (this commit) | not run on `v2` yet | WP01 checklist, first item: run the baseline | old Khoa branches (`m4/exm-20-bkt-elo`, `m4/schema-flashcards`, `m4/exm-14-fsrs`, `m4/cht-01-offline-extract`) are not on GitHub; the frontend is frozen, do not run its build |
