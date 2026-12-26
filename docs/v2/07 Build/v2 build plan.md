---
tags: [plan, build, team]
status: active
created: 2026-12-11
deadline: 2026-12-12 22:00
---
# v2 build plan — relay to 22:00 on 2026-12-12

> [!important] How to use this note
> - **The live status is `docs/v2/BEACON.md`** (in the repo, next to this vault). This note is the *map*; the beacon says *where we are*.
> - **Every AI session starts with `docs/v2/INSTRUCTIONS.md`.** It says how to take the baton, work, checkpoint and hand over.
> - Decisions behind this plan: [[Decisions 2026-12-11]] (deadline, relay, one `v2` branch, referee only on low confidence, lazy jobs, butler off without AI, sharing both steps, OCR engine). Do not reopen them.

## 1. The shape of the work
- **Relay, one at a time** (D2): only one person's AI works at any moment. Khôi and Khoa pass the baton at least 5 times. Each pass happens at a **checkpoint**: tests green (or a marked WIP), commit, push, beacon updated.
- **One branch, `v2`** (D4), created from `main`. Everyone commits to it. One final PR `v2` → `main` before 22:00.
- **Backend only** (D6). The old React frontend is frozen: don't edit it, don't run its build. The new UI plugs into the API later.
- **Work packages (WP)**: the queue below, in order. Each WP fits one AI session (about 1.5–2.5 h) and ends in a checkpoint. A WP can also be handed over in the middle: the beacon has a checklist for the WP in progress.

## 2. Time budget — read this at every handover
| | |
|---|---|
| Clock time left at the start (2026-12-11 afternoon → 2026-12-12 22:00) | about 31 h, including sleep |
| Estimated AI work in the queue | about **38 AI-hours** |
| What this means | One relay at a time **does not fit** unless sessions run faster than the estimates. Every part is a must (lead), so nothing is cut by an AI. At each handover the person taking the baton compares the beacon with the timeline in section 5 and **the human decides** what to do if behind (for example run two WPs at once, see section 6) |

## 3. The work packages
**Track** says which half of the system a WP belongs to (K = Knowledge: Books, assets, lecture, butler · P = Practice, Plan, Progress). In relay mode either person may do any WP; the track only groups related code.
**Reads** = vault notes to read before starting (beyond the always-read ones in INSTRUCTIONS.md).

| WP | Track | Est. | What | Needs | Reads |
|---|---|---|---|---|---|
| **00** | — | done | Repo checkpoint: this vault in `docs/v2/`, plan, beacon, instructions, ADR 0020, `AGENTS.md` v2 notice | — | — |
| **01** | — | 1.5 h | **Schema v2**: every new table + one Alembic migration | 00 | [[Q3 Progress]] (DB list), [[Book]], [[Asset]], [[Decisions 2026-12-11]] D17 |
| **02** | P | 1.5 h | **AI referee (A17) + No-AI switch + Claude default + lazy job runner** | 01 | [[A17 AI referee]], [[AI checking of algorithm results]], [[AI usage (API key)]] |
| **03** | K | 1.5 h | **Books + Courses** | 01 | [[Book]], [[Q1 Information]] |
| **04** | K | 2 h | **Assets** (all formats, versions, arrows) | 03 | [[Asset]] |
| **05** | K | 2 h | **File → Book (A13) + web course → Book** | 04 | [[A13 File to Book conversion]], [[Q1 Information]] |
| **06** | K | 1.5 h | **Measurement (A01) + rating blend (A10) + "is the asset real" (A21 part 1)** | 04 | [[A01 Asset measurement]], [[A10 Rating blend]], [[A21 Effort and luck checks]], [[Measurements]] |
| **07** | P | 2 h | **Answer pipeline**: grading (A16) + knowledge-or-luck (A21 part 2) + weak points BKT/Elo (A08) | 01 | [[A16 Answer grading]], [[A21 Effort and luck checks]], [[A08 Weak-point detection]] |
| **08** | P | 2 h | **Questions (A07) algorithm-first + exams from Books + exam difficulty (A09)** | 04, 07 | [[A07 Question generation]], [[A09 Exam difficulty]], [[Exam module]] |
| **09** | P | 1.5 h | **Stars (A15) + milestones (A04)** | 06, 07 | [[Star]], [[A15 Star rewards]], [[A04 Star milestones]] |
| **10** | P | 2 h | **Planner part 1 (A05)**: Books/assets as work, mixing rules, spare room, rest days, automatic replans | 06 | [[Scheduling algorithm]], [[A05 Scheduling]] |
| **11** | P | 2 h | **Planner part 2 (A05)**: deadline risk + rule breaking, lesson-hour exams, R36, R57, review missions, milestone load factor | 10 | same as 10 |
| **12** | K+P | 2 h | **Task ↔ Book (A06) + study time (A22) + Daily/Weekly (A18) + timetable import → Courses** | 10 | [[A06 Task understanding]], [[Task and Book link]], [[A22 Study time counting]], [[A18 Progress aggregation]], [[Q3 Progress]] |
| **13** | K | 1.5 h | **Organize (A02) + retrieval over assets (A19)** | 06 | [[A02 Organize and connect]], [[A19 Chat context retrieval]] |
| **14** | K | 2.5 h | **Lecture module (A12)** incl. unit quiz, cram drill, guided solving moved from chat | 07, 13 | [[Lecture]], [[A12 Lecture pattern]] |
| **15** | P | 2 h | **Quiz game "Luyện liên tục" (A14, FSRS)** + spaced-repetition review missions | 08, 11 | [[Quiz game]], [[A14 Question picker]] |
| **16** | K | 2.5 h | **Butler (A20)**: plan → own-words confirm → act → Stop/Undo; graded work + learn nudge; off without AI | 11, 14, 15 | [[Chat module]], [[A20 Butler commands]] |
| **17** | P | 1.5 h | **Sharing**: roles, invites, owner hand-over, per-member data | 04 | [[Book]] (sharing part) |
| **18** | P | 2.5 h | **Live co-editing**: step 1 WebSocket push + soft lock per asset; step 2 CRDT merge for Text boxes (`pycrdt-websocket`) | 17 | [[Book]] (co-editing callout) |
| **19** | K | 1.5 h | **OCR (A03)**: PaddleOCR + VietOCR + OpenCV, give-up rule, AI fallback | 05 | [[A03 OCR and image understanding]] |
| **20** | P | 1.5 h | **Notification timing (A23) + backend removals** (after showing the list to the human) | 09, 16 | [[A23 Notification timing]], [[Removed features]] |
| **21** | — | 2 h | **Benchmarks, reports, final PR** `v2` → `main` | all | [[Benchmark plan]] |

## 4. What each WP builds (and which old code it reuses)
**KEEP** = unchanged · **MOVE** = same code, new home · **EXTEND** = add to it · **REWRITE** = same job, new logic (the old code is the benchmark baseline) · **REMOVE** = deleted in WP20.

### WP01 — Schema v2
- `src/models/schemas.py` + `tables.py` + **one** Alembic migration in `alembic/versions/` + `docs/schema-changelog.md` (v2.0).
- Tables: Book (+ `schedule`, `deadline`, `status`, `finished_at`, `stars_total`, `source`, `board` JSON, `deleted_at`), BookMember (role), Asset (`format`, JSON `content`, `created_by`, `protected`, `source`, `ai_notes`, `measure` JSON, `user_rating`, `schedule`, `deleted_at`), AssetVersion, AssetLink (from, to, label, `kind` incl. prerequisite, `by`), StarEvent, AnswerLog, TopicMastery (**key = user + source asset**, D17), RefereeLog, ButlerAction, StudyTimeEvent, **Lecture, LectureUnit, LectureLesson, QuizSession, ReviewCard (FSRS)**; Question gets `asset_id`; StoredFile gets `book_id` (original file kept); User/preferences gets `ai_mode` (No-AI switch).
- Old tables stay until WP20 (Library, Wallet, CoinEvent, OwnedItem, LessonState, LessonAnswer).
- Done when: migration upgrades an empty DB and the current `main` DB; `pytest tests/models` green.

### WP02 — Referee, No-AI, Claude default, lazy jobs
- **New** `src/referee/`: `review(algorithm, input, result, confidence, ai_call, hard_checks, metric, tolerance)` → `RefereeDecision`; runs **only when confidence < threshold** (D7), AI available and No-AI off; shadow mode; writes RefereeLog; win-rate query.
- **EXTEND** `src/ai/llm.py`: default provider `anthropic` (the `AnthropicClient` in `openai_compat.py` already exists — no new file); quick tier Haiku 5.5, long tier Sonnet 5.5; `ai_available(user)` = key/quota present and No-AI off. Gemini + `stub` stay.
- **New** `src/core/jobs.py`: lazy job runner (D8) — a registry of due jobs run at the start of a request (like `GET /notifications` today), with a per-user "last run" guard.
- Account endpoint for the No-AI switch (`src/auth/`).
- Done when: referee tests with the stub (keeps algorithm / uses AI / shadow / timeout); No-AI switch blocks AI calls.

### WP03 — Books + Courses
- **New** `src/books/` (router, service). **EXTEND** `src/courses/`: holds Books; "Unsorted" Course created on demand; timetable import creates Courses.
- Book CRUD, card summary (assets count, time left, stars, linked tasks, % studied, scheduled, members), deadline / done button / late, trash (`deleted_at`, 30 days, restore), schedule choice.
- **Seam S2** `get_book_for(db, user, book_id, need)` — the only access check (owner-only now; roles in WP17).
- Done when: API tests incl. "another user's Book → 404".

### WP04 — Assets
- All formats from [[Asset]] (text, quiz, comparison, flash card, image, video, links) as JSON content validated per format.
- **Seam S1** `asset_text(asset)` (plain text of any format) · **Seam S3** `create_asset(db, user, book_id, data, created_by)`.
- AssetVersion on every change (30 days), restore; AssetLink arrows; copy to another Book; AI column + "accept"; "Session note" endpoint; web link → Links asset; Anki/Quizlet CSV → flash cards.
- Done when: round-trip tests per format; version restore test.

### WP05 — File → Book (A13)
- **MOVE** `src/library/parsing.py` → `src/books/parsing.py` (and upload checks / cp1258 decoding from `src/library/service.py`).
- A13: heading tree (font-size clustering), cut into assets, pick format (Q&A → quiz, term/definition → flash cards), XLSX / CSV / ipynb / ODT / ODP, code → text with code block; 3-choice dialog (new Book / asset in Book / merge into asset); original file attached to the Book.
- **EXTEND** `src/orchestrator/course.py`: web course → new Book, one asset per chapter.
- Library frozen tests: **move** to `tests/books/` (D14, list them in the LOGBOOK).
- Done when: sample PDF/DOCX/PPTX/XLSX become Books; no text lost (test).

### WP06 — A01 + A10 + A21 part 1
- `src/books/measure.py` (pure): length → difficulty → complexity → completion time + levels 1–5 + confidence (**Seam S4**); re-measure after every edit; reuse `normalize`/`key_words` from `src/exams/grading.py`.
- A10 blend (start 1 : 1, learns the user's bias). A21 part 1: junk / copy / paste-speed checks → `effort_factor`.
- Referee wired (shadow mode for A01). Benchmark: small labelled set in `eval/v2/`.

### WP07 — Answer pipeline
- **EXTEND** `src/exams/grading.py` (A16): comparison grading against the reference panel, Sure / Not sure / Don't know; `best_streak` removed.
- **New** `src/practice/answers.py` — **Seam S7** `record_answer(...)`: the single door for every graded answer → A21 part 2 flags → A08 → (stars hook for WP09).
- **REWRITE** `src/exams/mastery.py` → BKT + Elo (port Khoa's `m4/exm-20-bkt-elo` if pushed; else write from [[A08 Weak-point detection]]); old mean-of-10 kept as benchmark baseline. **Seam S9** `weak_topics(...)`.
- Frozen `tests/exams/test_frozen_weak_topics.py` updated (D14, reason in LOGBOOK).

### WP08 — A07 + exams from Books + A09
- **REWRITE** `src/exams/fallback.py` into the **main** generator (templates, cloze, definitions, PMI distractors, over-generate + rank); **KEEP** `checks.py`; AI only polishes, through the referee.
- **EXTEND** `src/exams/service.py`: sources = one/several Books, a Course, selected assets; both difficulty scales + contradiction block; personalized (weak topics, past mistakes); wrong answers → quiz / flash-card assets (S3).
- A09: exam level + `star_value`; target / felt levels through A10.

### WP09 — Stars + milestones
- **REWRITE** `src/progress/rewards.py` → star rules (A15, keep its shape and `MIN_ANSWERED`); **Seam S8** `award(...)`; StarEvent never deleted; Book flag totals.
- A04 percentiles 25/60/90 on the user's 28 days; labels Chưa tập trung / Bình thường / Tốt / Xuất sắc; streak (rest days neutral).
- Persona simulator in `eval/v2/` (light / normal / focused / cramming / farming).

### WP10 — Planner part 1
- **EXTEND** `src/planner/scheduler.py` (keep the 10 invariants green): **Seam S5** work from chosen Books/assets (minutes left from S4); R20–R26 (no same subject back to back, `SAME_COURSE_AFFINITY` removed); R34 spare room 20 %; R6/R7 rest days + "Study today"; R13 non-stop limit; R14 shorter sessions for hard material.
- **REMOVE** preview/accept + `next_suggestion` (DSH-03) in `src/planner/service.py`; **Seam S10** `replan(..., start="tomorrow")` automatic, with "what moved" (R44, R56).

### WP11 — Planner part 2
- Deadline risk = minutes left ÷ usable minutes; 8-level rule breaking, caps (8 h/day, breaks ≥ 5 min, non-stop ≤ 150 min); warnings at once (R48–R55); R36 refuse one broken rule; lesson-hour exams (R28–R30); R57 order learning (pairwise); weak-topic review missions (R39); milestone load factor × 0.85 / × 1.10 (D16).

### WP12 — A06 + A22 + A18
- A06 in `src/books/` (uses `quick_add.py`, `retrieval/search.py`): task → Book/asset link, effort, unlinked + retry (lazy job), user links never changed.
- A22 study time (focus timer, missions, exams, quiz; no double counting). A18 Daily / Weekly / streak / habit profile / needs-review flag / 20:00 low-day reminder.
- **Timetable import → Courses** (lead, 2026-12-11; there was no import in the code): an endpoint that takes the class timetable as CSV or a form (rows: weekday, start, end, Course code/name, room) → creates the class slots of the free-time grid **and the Courses they name** (reuse an active Course with the same code, case and spaces ignored; never touch archived ones); returns what was created; tests for duplicates, bad rows (422 with the row number) and the 409 `MOVE_REJECTED` rule of the free-slot endpoints.

### WP13 — A02 + A19
- A02: related assets, suggested arrows (added directly), layout with Undo, key terms, graph-view data.
- **EXTEND** `src/retrieval/search.py`: index **assets** (FTS5 / tsvector) + MMR; citations point to asset + original file page (`crossref.py` kept).

### WP14 — Lecture module
- **New** `src/lecture/`: A12 order (prerequisites, easy → hard), units from A02 clusters, gaps, reuse first, AI writes gaps only, protected → copy, AI column + highlight; rebuild on change (lazy) with changes highlighted; lessons into S5.
- **MOVE** from `src/orchestrator/teaching.py`: unit quiz, cram drill, guided solving (+ `src/safeguards/protocol_checks.py`); learner-level chip and "answer or learn?" **stay** in the chat code. Lesson-mode frozen tests move with them (D14).

### WP15 — Quiz game
- **New** `src/practice/quiz.py`: A14 FSRS (port `m4/schema-flashcards`, `m4/exm-14-fsrs` if pushed), "just hard enough", mixed subjects, sessions of 15, next session prepared (lazy) with 30 s minimum, quiz record per Course, "3 wrong and it stops"; due cards → daily review missions (chosen Books only).

### WP16 — Butler
- **New** `src/butler/` from `src/chat/` + `src/orchestrator/` (routing rules reused) + `src/planner/chat_actions.py` (first catalogue actions).
- **Seam S11** catalogue: name + args schema + `dry_run` + `apply` + `undo`; plan text → own-words confirmation read by AI → live execution → Stop + Undo → ButlerAction history; never delete Books/assets except its own creations in that chat; off without AI (D10).
- Books-first answers with citations; graded work allowed + learn nudge (**REWRITE** `src/safeguards/policy.py`); ~32 refusal eval cases updated (D14); suggestion triggers; CHT-10/11/12 removed.

### WP17 — Sharing
- BookMember roles (owner / editor / viewer), invites, owner hand-over to the longest editor, S2 with roles; per-member schedule, stars, weak points; AI uses the asking member's key.

### WP18 — Live co-editing
- Step 1: WebSocket endpoint, push changes, soft lock per asset (lock, heartbeat, release).
- Step 2: CRDT merge for Text boxes with `pycrdt-websocket` (backend); the Yjs client part comes with the new UI — test with a Python client.
- New dependencies: write the reason in the LOGBOOK (AGENTS.md §2).

### WP19 — OCR
- A03 with PaddleOCR (PP-OCR + PP-Structure) + VietOCR, OpenCV boxes/arrows; give-up rule; AI fallback = today's `read_handwriting.md` / `read_diagram.md` prompts (D12). RapidOCR if PaddleOCR will not install.

### WP20 — Notifications + removals
- A23 Thompson sampling for send time; deadline-risk warning no longer limited to the last 7 days.
- **REMOVE** (show the list from [[Removed features]] to the human first): Library code, guest/demo accounts, coins/shop/wallet, chat lesson mode leftovers, replan preview, DSH-03, CHT-10/11/12. Frozen tests per D14.

### WP21 — Finish
- `eval/v2/` report per algorithm (data, results, AI win rate, limitations, tests) — small data sets are fine, say so in the limitations.
- Full `pytest` + `ruff`, `docs/api.md` complete, `openapi.json` exported for the UI team, final PR `v2` → `main`.

## 5. Timeline (target)
| Until | WPs done | Notes |
|---|---|---|
| 2026-12-11 20:00 | 01–03 | schema, referee, Books |
| 2026-12-12 02:00 | 04–07 | assets, files, measurement, answers |
| 2026-12-12 10:00 | 08–12 | exams, stars, planner, progress |
| 2026-12-12 16:00 | 13–17 | organize, lecture, quiz, butler, sharing |
| 2026-12-12 21:00 | 18–21 | co-editing, OCR, removals, reports, PR |

## 6. If behind: parallel-safe pairs (the human decides)
Relay is the plan (D2). If the timeline slips, these pairs touch different folders and can run at the same time on two machines, both committing to `v2` (pull before every commit):
- WP07 (P: exams/practice) ‖ WP05 (K: books/parsing)
- WP10–11 (planner) ‖ WP13 (retrieval) or WP19 (OCR)
- WP17–18 (sharing) ‖ WP14 or WP16

## 7. The seams (how the parts call each other)
| Seam | Function | Lands in | Stub until then |
|---|---|---|---|
| S1 | `books.service.asset_text(asset) -> str` | WP04 | `asset.title` |
| S2 | `books.service.get_book_for(db, user, book_id, need)` | WP03 (roles WP17) | — |
| S3 | `books.service.create_asset(db, user, book_id, data, created_by)` | WP04 | — |
| S4 | `books.measure.measure(asset) -> AssetMeasure` | WP06 | 20 min, level 3, confidence 0 |
| S5 | `books.service.schedulable_work(db, user)` | WP10 | — |
| S6 | `referee.review(...) -> RefereeDecision` | WP02 | — |
| S7 | `practice.answers.record_answer(db, user, data) -> AnswerLog` | WP07 | — |
| S8 | `progress.stars.award(db, user, action, inputs)` | WP09 | returns None (call it anyway from WP04–08) |
| S9 | `progress.mastery.weak_topics(db, user, course_id=None)` | WP07 | — |
| S10 | `planner.service.replan(db, user, reason, start="tomorrow")` | WP10 | no-op |
| S11 | butler catalogue entry (`dry_run` / `apply` / `undo`) | WP16 | — |

Shapes live in `src/models/schemas.py` (AGENTS.md §4). A seam signature changes only with a note in the beacon.

## 8. Done for every WP
1. `pytest` green for the touched areas with `LLM_PROVIDER=stub`, no network; `ruff check .` clean.
2. Each algorithm: confidence score, `referee.review` (S6), works with No-AI on.
3. A small benchmark in `eval/v2/` with limitations written down.
4. `docs/api.md` updated for new endpoints; one LOGBOOK row per session.
5. Commit + push + beacon updated.
