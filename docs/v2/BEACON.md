# BEACON — where the v2 rebuild is right now

> Read `docs/v2/INSTRUCTIONS.md` first. Update this file at every checkpoint and hand-off.
> Plan: `docs/v2/07 Build/v2 build plan.md` · Decisions: `docs/v2/06 Decisions/Decisions 2026-12-11.md`

## Now
| | |
|---|---|
| **Baton** | Khôi — Claude Code (Opus 5.5) — since 2026-12-11 |
| **Branch** | `v2` (from `main` `e98fbb3`) |
| **Last checkpoint** | WP01 done — `f85d5eb` — 2026-12-11 |
| **WP in progress** | WP02 AI referee + No-AI + Claude default + lazy jobs (not started) |
| **Deadline** | 2026-12-12 22:00 |
| **On the timeline?** | yes (target: WP01–03 done by 2026-12-11 20:00) |

## WP in progress: checklist
WP02 — AI referee + No-AI switch + Claude default + lazy jobs (plan section 4, WP02)
- [ ] Read first: `src/ai/llm.py` (`get_llm`, tiers, `HARD_LLM_*`), `src/ai/openai_compat.py` (`AnthropicClient` already exists), `src/core/config.py`, `src/notifications/service.py` (today's lazy pattern), `src/auth/ai_usage.py`
- [ ] `src/referee/__init__.py` + `src/referee/service.py`: `review(db, user, algorithm, input, result, confidence, ai_call, hard_checks, metric, tolerance)` → `RefereeDecision` (add the schema to `schemas.py` in a small `schema:` commit). Runs AI **only when confidence < `REFEREE_CONFIDENCE_THRESHOLD`** (new setting, start 0.6), AI available and No-AI off (D7); same result → `confirmed`; hard checks fail → `kept_algorithm`; metric better by `REFEREE_MARGIN` (5 %) → `used_ai`; no metric → `shadow`; timeout → `timeout`; every case writes `RefereeLogRow`
- [ ] `referee.win_rates(db, algorithm)` → AI win share per confidence bucket (0–0.2 … 0.8–1)
- [ ] `ai_available(user)` in `src/ai/llm.py`: False when `user.ai_enabled` is False or no usable key; every AI entry point checks it
- [ ] Claude default: `LLM_PROVIDER` default `anthropic` in config/.env.example; quick tier = `claude-haiku-5-5`, long tier = `claude-sonnet-5-5` (settings, not hard-coded); Gemini + stub stay; tests stay on `stub`
- [ ] No-AI switch through `PATCH /api/v1/auth/me` (`UserUpdate.ai_enabled`); `UserPublic.ai_enabled` returned; test that AI calls are refused when off
- [ ] `src/core/jobs.py`: lazy job registry (`register(name, fn, every)`, `run_due(db, user)`), called from one FastAPI dependency at the start of a request; per-user last-run guard (in memory is fine, jobs must be idempotent) (D8)
- [ ] Tests in `tests/referee/` and `tests/core/test_jobs.py` (stub provider, no network)
- [ ] `docs/api.md` (No-AI switch), `docs/v2/BEACON.md` seams S6 → done
- [ ] Commit, push, WP02 → done, WP03 → doing with its checklist

## Work packages
| WP | What | Status | Commit | Notes |
|---|---|---|---|---|
| 00 | Repo checkpoint: vault, plan, beacon, instructions, ADR 0020 | done | `ef85d64` | |
| 01 | Schema v2 | done | `f85d5eb` | `MasteryState` = the vault's TopicMastery (name clash); v2.0 in schema-changelog |
| 02 | AI referee + No-AI + Claude default + lazy jobs | doing | | |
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
| S6 `referee.review` | in progress (WP02) |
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
