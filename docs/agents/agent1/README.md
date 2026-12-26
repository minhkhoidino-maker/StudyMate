# Agent 1 (scripts): teaching protocols for StudyMate

For Khôi (lead). Phase 1 (2026-11-27) was approved; this version is updated with the lead's
answers to the 17 open questions (same day). These files are design documents: the only code so
far is the schema PR on branch `lead/schema-teaching-protocols` (v1.17). Ideas here follow
[docs/ideas.md](../../ideas.md): each part is built through the normal workflow (AGENTS.md
section 8: branch, tests, eval, LOGBOOK row).

## What "scripts" means here

Short Markdown **cards** in `src/ai/prompts/protocols/` that the app's AI follows, **chosen by code**
in `src/orchestrator/`, and **checked by code** afterwards, with one rewrite and a fallback (the
pattern of `chat_protocol.md` + `check_answer` and `guided_tutor.md` + `check_guided`). One small
card per situation (≈ 250–650 tokens seen by the model), level blocks for primary / middle / high /
university, structured output only through `generate_json` with a `schemas.py` model, every step
labelled **hard** (Claude Sonnet, Branch B) or **cheap** (free models). Urgency is computed by code
from the planner; the AI may only estimate effort as an input.

## Files (read in this order)

| File | What it holds |
|---|---|
| [references.md](references.md) | 27 sources: 24 opened and checked, 1 catalogue record only, 1 safety fact confirmed on a .gov.vn page (111), plus 8 that could not be opened |
| [inventory.md](inventory.md) | What exists today mapped to the request types, keep / extend / replace, with file:line references (corrected 2026-11-27: some Phase 1 numbers were offset) |
| [situations.md](situations.md) | 35 situations: 4 request types × 3 urgency levels, exams, scheduling, mixed cases |
| [protocols/00-framework.md](protocols/00-framework.md) | Card format, learner level (inferred + chip), urgency algorithm (+ AI effort estimate as input), selection order, data tags, tiers (+ cap setting), checks, token budget, shared rules (+ math rule), lesson state (visible tree), schema list |
| [protocols/infer_level.md](protocols/infer_level.md) | **New:** guess the school level from what the student posts; code signals first; chip to correct |
| [protocols/general_question.md](protocols/general_question.md) | Type 1: a study question or definition not from files |
| [protocols/file_lesson.md](protocols/file_lesson.md) | Type 2: learn a lecture/file as a **visible tree** (units → sub-units with minutes), terms first, examples, reminders, quiz per unit counting toward mastery |
| [protocols/cram_review.md](protocols/cram_review.md) | Deadline very near: triage + practice-first drill |
| [protocols/guided_solve.md](protocols/guided_solve.md) | Type 3: multi-file problem solving; integrity from signals **and asking the student** when unclear |
| [protocols/support_stressed.md](protocols/support_stressed.md) | Type 4: stressed path; crisis stays code-only with the approved level-aware texts |
| [protocols/exam_grade_essay.md](protocols/exam_grade_essay.md) | Essay grading built on Khoa's EXM-24 system, plus checkable evidence quotes |
| [protocols/exam_supervise.md](protocols/exam_supervise.md) | Second AI pass on questions and keys |
| [protocols/schedule_interview.md](protocols/schedule_interview.md) | Scheduling: questions only, then a confirm card |
| [protocols/offer_revisit.md](protocols/offer_revisit.md) | Revisit offers; option A (existing cards) |
| [math-and-markdown.md](math-and-markdown.md) | **New:** why math came back as code in the lead's test, and the prompt + check + renderer fix |
| [library-code-and-diagrams.md](library-code-and-diagrams.md) | **New:** code-file uploads chunked by lines, and `read_diagram.md` for pictures in lecture files |
| [tools.md](tools.md) | Read and write tool contracts (IDEA-001 Phase 4 design) |
| [message-parts.md](message-parts.md) | Chat parts and the side "lesson" tab (tree), matching schema v1.17, for Agent 2 |

Cards with full draft prompts: `infer_level`, `general_question`, `lesson_plan`, `lesson_unit`,
`unit_quiz`, `cram_plan`, `cram_turn`, `solve_plan`, `solve_turn`, `solve_check`,
`support_stressed`, `exam_grade_essay`, `exam_supervise`, `schedule_interview`, `offer_revisit`
(15), the shared `_rules.md`, and `read_diagram.md` (library prompt).

## The lead's answers (2026-11-27) and where they went

| Q | Answer | Changed in |
|---|---|---|
| 1 learner level | the AI infers it from messages and files, saves it, shows a chip to correct it; no onboarding question | framework §3, infer_level.md, `User.learner_level` + `learner_level_source` (v1.17) |
| 2 legal check | not needed (small, non-public project) | removed |
| 3 web for children | stays on for all levels | framework §3, situations S30/S35, references R25 |
| 4 parents, session length | no parent confirmation; 30-minute minimum kept | offer_revisit |
| 5 one confirm vs two | option A: two presses, existing cards | offer_revisit, tools, message-parts (no `revisit` card type) |
| 6 quiz answers | count toward mastery/readiness | `LessonAnswer` (v1.17), file_lesson §5, framework §11 |
| 7 flagged chunks | keep for explanations; exclude from quizzes, exams, term lists | framework §6, file_lesson, situations S29 |
| 8 integrity | signals + ask the student when unclear; graded never solved in full | guided_solve §2, `Integrity` / `LearnIntent` (v1.17) |
| 9 plan visibility | show the full plan as a navigable tree with time estimates in the side tab | file_lesson, message-parts §2.10, `UnitPlan` / `LessonView` (v1.17) |
| 10 urgency | constants kept; AI may estimate effort as an input | framework §4, `EffortEstimate`, `Urgency.effort_from_ai` (v1.17) |
| 11 Sonnet budget | no limit now; cap setting, default off | framework §7 (`HARD_TIER_DAILY_CAP`, config PR later) |
| 12 code files, pictures | yes to both; Agent 1 builds them | library-code-and-diagrams.md, `CODE_FILE_TYPES` + `Chunk.kind/line_start/line_end` (v1.17) |
| 13 crisis texts | approved; confirm 111 on .gov.vn | done: number confirmed (baohiemxahoi.gov.vn, 2017 notice); "free/24/7" not on a .gov.vn page, so not claimed (support_stressed §11, R27) |
| 14 replacements | yes, one PR each with eval before/after | build order below |
| 15 essay evidence | study Khoa's grading first, add only if it fits | exam_grade_essay §1b: fits as an optional field; `RubricScore.evidence` (v1.17) |
| 16 supervisor cost | yes | exam_supervise |
| 17 LaTeX + math as code | fix guided_tutor.md; make cards and checks produce proper math | math-and-markdown.md, framework §10, `math_not_code` in the cards' checks |

## Build order

1. **Done (this task):** `schema:` PR, branch `lead/schema-teaching-protocols` (v1.17), with
   Agent 2's `aquarium_scene` and Agent 3's BUG-03 / BUG-04 / BUG-16 validators.
2. After Agent 3's fixes in `handlers.py`, `pipeline.py`, `search.py`: framework code
   (`render_card`, `urgency`, `level`, `select_protocol`, `protocol_checks.py`) with stub tests.
3. Prompt PRs, one each with eval before/after: the math rule (`guided_tutor.md`, `web_answer.md`,
   `chat_protocol.md`, `answer_quality` rules), `exam_grade_essay`, `support_stressed` (+ fixed
   crisis texts), `general_question`.
4. Library PR: code files by lines + `read_diagram.md` (pictures in files).
5. `schedule_interview`, `offer_revisit`, `infer_level`.
6. `file_lesson` + `cram_review` (+ the two endpoints, with Agent 2's UI parts).
7. `guided_solve`, then `exam_supervise`, then Branch B tiers.

## Still for the lead

1. Review schema v1.17 (one PR, many models; details in `docs/schema-changelog.md` on the branch).
2. BUG-03 scope: `null` is rejected only for fields whose column is NOT NULL; nullable fields
   (`school_year`, `study_goal`, `weekly_target_hours`, `preferred_start/end`, `learner_level`)
   still accept `null` to clear them. Confirm that reading of "reject".
3. BUG-16: the schema can only check a PATCH that sends both `preferred_start` and `preferred_end`;
   a PATCH with one of them must be checked against the stored value in the service (Agent 3 or
   the settings owner).
4. `aquarium_scene` default: `lively` (the lead wants livelier pages, IDEA-006); the UI must still
   respect reduced motion. Change the default if Agent 2 prefers `calm`.
5. Frontend accept lists for code files (three copies of the extension list) wait for the library
   PR, so the UI does not offer `.py` before the parser handles it well.
