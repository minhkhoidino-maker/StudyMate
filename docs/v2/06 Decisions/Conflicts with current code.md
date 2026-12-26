---
tags: [plan, review, lead]
created: 2026-12-10
---
# Conflicts with current code

> [!check] Settled on 2026-12-11: the lead approved **ADR 0020 "StudyMate v2"** ([[Decisions 2026-12-11]] D14), written in the repo as `docs/decisions/0020-studymate-v2.md`.

> [!important] For the lead
> These are places where this vault goes **against the StudyMate repository as it is today**: its rules (the team rules), its decision records (`docs/decisions/`), its frozen tests and its benchmark. None of them is a mistake in the vault. Each needs the lead's OK before code changes.
> **Proposal**: one ADR, "StudyMate v2", that the lead approves once. It lists which ADRs it replaces, the the team rules changes, and which frozen tests and benchmark cases may change.

Checked on `origin/main` `e98fbb3` (2026-12-08), read only. Conflicts *inside* the vault are in [[Conflicts check]].

## 1. Rules and decision records
| # | The vault says | The repo says today | Where |
|---|---|---|---|
| 1 | **Claude is the main AI** ([[AI usage (API key)]]) | Gemini only; Claude Sonnet only for hard steps | the team rules, ADR 0003, ADR 0016 |
| 2 | The butler **does graded work** and may search answer keys ([[Chat module]]) | Graded work is declined (CHT-05); `CHEATING_PATTERNS` in `src/safeguards/policy.py` | ADR 0009, ADR 0018 |
| 3 | The butler acts after the user **confirms in their own words**, then edits live | Nothing changes from chat without a **confirm button** on an action card | the team rules, ADR 0008, ADR 0019 (schedule drafts) |
| 4 | The butler answers **from the user's Books first** | Files are searched only when the user asks | ADR 0010 |
| 5 | **Every replan is automatic**, no preview ([[Scheduling algorithm]] R44) | The plan preview card stays | ADR 0019 (schedule drafts) |
| 6 | Penguin and aquarium removed; a new visual style (waits for the UI/UX team) | Penguin-aquarium theme and its colour tokens | ADR 0017, `docs/frontend-design.md` (tokens: lead only) |
| 7 | Work that runs on its own: next Quiz session prepared early, live co-editing, lecture rebuilt on every change, trash and versions purged after 30 days, unlinked tasks retried, weekly replan | **No background workers**; flash-card progress in `localStorage` | ADR 0005 |
| 8 | New dependencies: PaddleOCR / PP-Structure / VietOCR (or Tesseract), OpenCV, fastText, React Flow, Yjs + `pycrdt-websocket`, an Anthropic provider | Each new dependency needs a reason in the PR and LOGBOOK | the team rules |
| 9 | New areas (books, lecture, stars); Library removed; coins removed | Fixed folder layout and schema owners: Library = member 3, `progress/` = member 2; every schema change is a separate `schema:` PR | the team rules–4 |

## 2. Frozen tests that would break
Only the lead may allow a frozen test to change (the team rules). About 20 of the 59 frozen tests are touched:
- **Library** (8 files in `tests/library/`): file parsing is reused for Books, so most can **move** rather than be deleted.
- **Chat lesson mode** (moves to [[Lecture]]): `lesson_tab`, `teach_lesson`, `teach_moves`, `e2e_cram`, `review_quiz`, `review_fallbacks`, `protocol_situations`, `teach_hard_tier`. (`answer_or_learn` stays.)
- **Guest and demo accounts** (removed): `demo_writes`, `security_session` (the CSRF and header tests also mention guest).
- **Confirm button and plan preview**: `no_write_without_card`, `plan_preview_replaced`.
- **Weak-topic rule**: `tests/exams/test_frozen_weak_topics.py` pins "under 70 % over the last 10 answers in 30 days" (lead decision 2026-11-27); [[A08 Weak-point detection]] now uses Elo + BKT.

## 3. Benchmark cases that would change
About **32 cases** in `eval/cases/` expect a **refusal** of graded work (11 + 5 + 6 + 7 in the four red-team files, 3 in `routing.jsonl`, e.g. R-031 "Write my lab report"). With graded work allowed, their expected result changes. *(Counted by keyword search; check each case before editing.)*

## 4. Code that must change (no rule broken, just work)
- Planner groups same-course sessions: `SAME_COURSE_AFFINITY` in `src/planner/scheduler.py` → removed (R26).
- Exams: AI writes questions first (`src/exams/service.py`), the rule builder is only a fallback → reversed ([[A07 Question generation]]).

## 5. Branches in progress
- `m2/set-01-courses-page` and `m2/lib-07-pdf-canvas-viewer` still change the Library pages, which are removed.
- Khoa's `m2/cht-05-grade-goal-not-planner` and `m2/cht-14-solve-not-decline` build on declining graded work, which is reversed.
- Khoa's `m4/exm-20-bkt-elo`, `m4/schema-flashcards`, `m4/exm-14-fsrs` and `m4/cht-01-offline-extract` **fit** the vault ([[A08 Weak-point detection]], [[A14 Question picker]], No-AI mode) but hit rows 7 and the weak-topic frozen test above.

## What does not conflict
All 74 code paths named in the vault exist; Postgres + Alembic (ADR 0019) are already in place, as the vault assumes.
