# 0020. StudyMate v2: algorithm-first rebuild around Books and assets

Date: 2026-12-11 · Status: accepted · Decider: lead (Khôi)

## Context
At the milestone 2 presentation the teacher judged StudyMate an "AI wrapper": most features
depended on the AI's output and the chat was the centre of the product. The lead wrote a new
description (the Obsidian vault now in [docs/v2/](../v2/), start with
`docs/v2/00 Start here/Overall description.md`) and settled its open points on 2026-12-10 and
2026-12-11 (`docs/v2/06 Decisions/`). This ADR approves, once, every place where that description
goes against the rules and earlier ADRs of this repository
(`docs/v2/06 Decisions/Conflicts with current code.md`).

## Decision
1. **Books and assets replace the Library.** Files become Books made of assets (text, quiz,
   comparison, flash card, image, video, links) on a whiteboard. Old Library files are dropped,
   not migrated.
2. **Algorithms first.** Every feature is an algorithm with a confidence score (A01–A23 in
   `docs/v2/04 Algorithms/`). AI checks **only low-confidence results** through the AI referee
   (A17), which keeps the algorithm's result unless a measurable check says AI's is better, and
   logs both. A **No-AI switch** on the account turns AI off; every page must still work.
3. **Chat becomes a global butler.** It plans, the student confirms **in their own words** (read by
   AI), the normal algorithms do the work live, with Stop + Undo and an action history. Without AI
   the butler is off ("Needs AI"). Teaching moves to a Lecture module.
4. **Graded work is allowed** in the butler, with "Books first" answers, citations and a learn
   nudge (offer a lesson or quiz, log the weak point). Answer-key web searches are allowed.
5. **Every replan is automatic** (from tomorrow; today only to save a deadline or add work) and
   says what moved. The plan preview card is removed.
6. **Stars replace coins**; the shop, skins, mascot and aquarium are removed.
7. **Claude is the default AI** (Haiku 5.5 quick jobs, Sonnet 5.5 long writing) through the
   existing `AnthropicClient`; Gemini and `stub` stay as fallback; tests use `stub`.
8. **Book sharing** with roles (owner / editor / viewer) and live co-editing (soft lock per asset,
   then CRDT merge for Text boxes).
9. **Background work is lazy**: due jobs run on the user's next request; still no worker process.
10. **Work mode until 2026-12-12 22:00**: one integration branch `v2`, relay between Khôi and Khoa
    with a beacon (`docs/v2/BEACON.md`, `docs/v2/INSTRUCTIONS.md`), one final PR `v2` → `main`.

## What this replaces or amends
| ADR / rule | Change |
|---|---|
| ADR 0003, 0016 (Gemini default, Claude only for hard steps) | Claude is the default; tiers stay |
| ADR 0005 (no background workers) | still no worker; lazy jobs added; FSRS cards move to the server |
| ADR 0008, 0019-schedule-drafts, AGENTS.md §6.9 (confirm button) | own-words confirmation in the butler; plan preview removed |
| ADR 0009, 0018 (graded work declined, tutor protocols in chat) | graded work allowed; teaching protocols move to the Lecture module |
| ADR 0010 (files only when asked) | the butler answers from the student's Books first |
| ADR 0015 (shared library dropped) | Books can be shared; ADR 0015's problem (files nobody owns) does not apply: a shared Book always has an owner |
| ADR 0017 (penguin-aquarium theme) | removed; the new visual style comes from the UI/UX team |
| AGENTS.md §3 (folders), §4 (owners), §8 (branch + PR per use case) | new areas `books/`, `lecture/`, `butler/`, `referee/`, `practice/`; owners Khôi (Knowledge) and Khoa (Practice, Plan, Progress) until the lead changes it; `v2` integration branch |
| AGENTS.md §2 (dependencies) | allowed with a reason in the LOGBOOK: `paddleocr` + `paddlepaddle` (or `rapidocr-onnxruntime`), `vietocr`, `opencv-python-headless`, `pycrdt`, `pycrdt-websocket`, an FSRS package if used |

## Frozen tests and benchmark cases allowed to change
Each change is listed in the LOGBOOK row of the session that makes it (AGENTS.md §8).
- **Library → Books (move, keep the checks):** all `tests/library/test_frozen_*.py`.
- **Chat lesson mode → Lecture (move):** `tests/orchestrator/test_frozen_lesson_tab.py`,
  `test_frozen_teach_lesson.py`, `test_frozen_teach_moves.py`, `test_frozen_e2e_cram.py`,
  `test_frozen_review_quiz.py`, `test_frozen_review_fallbacks.py`,
  `test_frozen_protocol_situations.py`, `test_frozen_review_solve.py`,
  `tests/ai/test_frozen_teach_hard_tier.py`. (`test_frozen_answer_or_learn.py` and
  `test_frozen_learner_level.py` stay.)
- **Guest and demo removed:** `tests/auth/test_frozen_demo_writes.py`; the guest parts of
  `test_frozen_security_session.py`, `test_frozen_security_csrf.py`,
  `test_frozen_security_headers.py`.
- **Confirm button and plan preview:** `tests/orchestrator/test_frozen_no_write_without_card.py`,
  the plan-preview frozen test, `test_frozen_schedule_edit.py` where it expects a card.
- **Weak topics:** `tests/exams/test_frozen_weak_topics.py` (BKT + Elo replaces the mean of 10).
- **Graded work allowed (lead, 2026-12-11, D23):** the graded-work case of
  `tests/orchestrator/test_frozen_private_chat.py` (now a `graded_work` event, kind and rule only).
- **Benchmark:** about 32 cases in `eval/cases/` that expect a refusal of graded work.

## Consequences
- The old React frontend is frozen until the new UI arrives; it may stop working as endpoints
  change.
- Every algorithm needs a confidence score, a referee hook, tests and a small benchmark with
  written limitations (`eval/v2/`).
- The evaluation can show the teacher, with numbers, when AI beat the algorithm (referee win-rate
  table) and that the app runs with AI switched off.
