<!-- [Antigravity 2026-11-28] Continuous handoff beacon for Claude -->
# Antigravity Handoff Beacon (for Claude at 12:30)

- **Started:** 2026-11-28 08:39 (+07:00)
- **Last Checkpoint:** 2026-11-28 11:50 (+07:00)
- **Operator:** Antigravity (working for Khôi, lead)
- **Status:** `Stage 5 COMPLETE & VERIFIED (891 passed, 0 xfailed) on lead/integration-phase2; Stage 6 starting`
- **Main branch (`9e5fca1`) & Phase 1 checkpoint (`lead/integration-phase1` at `57e2501`):** untouched.
- **Claude's `.claude/worktrees/` folders:** all 4 preserved intact and clean.

## Signature Convention (Searchable across repo)

Every line/block added or edited by Antigravity carries one of:
- Python: `# [Antigravity 2026-11-28 <USE-CASE-ID>]` (and `# [Antigravity 2026-11-28: enabled]` on un-xfailed frozen tests)
- TypeScript / TSX: `// [Antigravity 2026-11-28 <USE-CASE-ID>]`
- Markdown: `<!-- [Antigravity 2026-11-28 <USE-CASE-ID>] -->`
- Git commits: `[Antigravity]` suffix + `Co-Authored-By: Antigravity <noreply@google.com>`

## Branch & Worktree State

| Worktree | Branch | Final Commit | State |
|---|---|---|---|
| `agent-a4e03963817d3899e` | `lead/docs-three-agent-project` | `c7820af` | Clean (untouched) |
| `agent-a64accf895a0829f8` | `lead/cht-17-lesson-tab-ui` | `e6c4dae` | Clean (Agent 2 UI snapshotted) |
| `agent-a6882a92cf767f87b` | `lead/cht-14-acceptance-tests` | `cc4beb1` | Clean (Agent 3 frozen tests snapshotted; reverted stray 1-line whitespace diff in `test_guided_tutor.py`) |
| `agent-ac3b6d21a1ccbbe1e` | `lead/integration-phase2` | see `git log -1` | Clean (unified Phase 2 integration head) |

Intermediate branches created/updated in `agent-ac3b6d21a1ccbbe1e`:
- `lead/cht-17-lesson-tab-api` (`88d2780`): `CHT-17` lesson tab API, unit quiz grading, tree nav, revisit offers, topic mastery.
- `lead/lib-14-code-and-diagrams` (`86a34ee`): `LIB-14` code upload/chunking/search + `LIB-15` `read_diagram.md` & embedded figure extraction.
- `lead/integration-phase2`: merges `lead/schema-chunk-ids` (`451bcf3`), `lead/set-07-scene-setting-account` (`a8dc9dd`), `lead/lib-14-code-and-diagrams` (`86a34ee` incl. `lead/cht-14-protocol-wiring` & `lead/cht-17-lesson-tab-api`), `lead/cht-17-lesson-tab-ui` (`e6c4dae`), and `lead/cht-14-acceptance-tests` (`cc4beb1`), plus the 7 post-integration `src/` edge-case fixes, regenerated OpenAPI TS types, and enabled frozen tests.

## Progress Log

- [x] **Stage 0:** Snapshotted `lead/cht-14-acceptance-tests` (`cc4beb1`) and `lead/cht-17-lesson-tab-ui` (`e6c4dae`).
- [x] **Stage 1 (`CHT-17`):** Implemented `GET /api/v1/chat/conversations/{conversation_id}/lesson`, `POST /api/v1/chat/lessons/{lesson_id}/quiz`, unit quiz emission + server-only `pending_quiz` storage, `LessonAnswerRow` in `src/progress/service.py`, tree jump (`uX.sY`), `RevisitOfferPart` + `revisit_declined_at` persistence, `refresh_level` retry fix (`ACC-12`), and `docs/api.md`.
- [x] **Stage 2 (`LIB-14`, `LIB-15`):** Implemented binary NUL guard, indentation preservation in `_split_code_pages`, line-aligned `chunk_code`, snake/camel identifier expansion in `src/retrieval/search.py`, `src/ai/prompts/read_diagram.md`, drawing photo second pass, and embedded PPTX/PDF/DOCX image extraction (`kind="figure"`, capped & deduped, LIB-03 scanned).
- [x] **Stage 3 (`lead/integration-phase2`):**
  - Fixed 7 edge cases discovered against Agent 3's frozen suite without changing any frozen test assertion:
    1. `LEAVE_WORDS` now matches `"thôi, dừng bài học"` (`teaching.py`).
    2. `judge_attempt` / `_solve_reply` never leak `hints[2]` (`HINT3-7Q`) when the student repeatedly sends `_REVEAL` requests on `graded` work (`teaching.py`).
    3. `guess_level` skips `evidence_real` when `guess.evidence` is empty `""` (`level.py`).
    4. `classify_by_rules` skips `Route.planner` for `PROBLEM_WORDS` requests like S10 `"2 tiếng nữa nộp lab socket, ..., làm sao viết..."` (`rules.py`), and `build_solve_plan` / `_solve_reply` pass `urgency_line(ctx.urgency)` (`teaching.py`).
    5. `solve_turn` proceeds directly to `build_solve_plan` when `integrity == unknown` and files are attached (`S25`), while still asking `learn_intent` when no files are attached (`S08`, `CHT-18`) (`teaching.py`).
    6. `lesson_turn` returns `ChoicesPart(purpose=pick_file)` when no files matched and ready files exist (`S28`) (`teaching.py`, `messages.py`).
    7. `handlers._sources_block` marks flagged chunks with `flagged="true"` (`S29`) (`handlers.py`).
  - Ran `npm --prefix frontend run gen:types` (`schema.d.ts` updated), replaced temporary types in `frontend/src/api/lessonTypes.ts` with `Model<'...'>`, fixed `Step` prop (`SubUnitView | SubGoalView`) in `LessonTree.tsx` + `goal: ''` in `parts/fixtures.ts`, and added `CODE_FILE_TYPES` extensions to upload `accept` lists (`ChatThread.tsx`, `LibraryPage.tsx`, `OnboardingPage.tsx`).
  - Enabled **33** previously-`@WAIT` frozen tests across `test_frozen_code_and_diagrams.py` (6/6), `test_frozen_lesson_tab.py` (9/9), `test_frozen_answer_or_learn.py` (4/4), `test_frozen_learner_level.py` (4/5), and `test_frozen_protocol_situations.py` (10/24). **15** `@WAIT` xfails remain strictly for unbuilt Phase 2b cards.
- [x] **Stage 4:** Updated `LOGBOOK.md` (row 124), `docs/agents/board.md`, and this beacon.
- [x] **Stage 5 (Phase 2b Protocol Cards):**
  - Wired `general_question` (`S01`, `S02`, `S03`, `S33`, `ACC-12` grade-level test) without changing legacy non-`protocol:` checks.
  - Wired `support_stressed` + crisis `SafetyBannerPart` (`S11`–`S14`), fileless topic-only `cram_review` (`S03` review, `S26` with `hoảng` mood detection and stressed workload venting carve-out).
  - Wired `schedule_interview` (`S20`), `session_create` action card (`S22` + frontend `SessionCreateCard` & i18n keys), `exam_grade_essay` (`S15`), and `_supervise_questions` / `exam_supervise` (`S18`).
  - Enabled all **15** remaining `@WAIT` frozen tests across `test_frozen_learner_level.py` (1) and `test_frozen_protocol_situations.py` (14).

## Verification Results (on `lead/integration-phase2`, after Stage 5 edits)

- `ruff check .` → **All checks passed!**
- `python -m pytest -q` (stub provider, `BypassSandbox: true`) → **891 passed, 0 xfailed, 0 failed**
- `npm --prefix frontend run lint` (`oxlint src`) → **0 errors** (20 pre-existing warnings)
- `npm --prefix frontend test` (`vitest run`) → **47 passed (9 files)**
- `npm --prefix frontend run build` (`tsc -b && vite build`) → **clean (804 ms)**
*(Note: `frontend/node_modules` in `agent-ac3b6d21a1ccbbe1e` is an NTFS junction to `agent-a64accf895a0829f8/frontend/node_modules`, git-ignored.)*

## Next for Claude at 12:30

1. **Stage 6 / Branch B (`ADR 0016`):** Check whether Stage 6 checkpoint commit landed below or finish if interrupted.
2. **Phase 3 (Integration & Hardening):**
   - Agent 2: run `frontend/e2e/visual.mjs` & `parts-shot.mjs` on `lead/integration-phase2` (360/1280 px, light/dark, vi/en, reduced motion, axe).
   - Agent 3: security/CSRF pass (`D10`: Origin/CSRF check on writes, session rotation/expiry) + held-out red-team & `eval/cases/protocol_quality.jsonl` real-provider before/after runs.
3. **Lead Review:** Confirm `test_s25` behavior (skipping `learn_intent` when files are attached), review schema changelog `v1.17`–`v1.19`, and open PRs from `lead/integration-phase2` (or split branches) into `main`.
