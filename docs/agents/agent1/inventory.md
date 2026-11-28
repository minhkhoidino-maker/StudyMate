# Inventory: what exists today and what happens to it

Checked against commit `9e5fca1` (main, 2026-11-27). Each item: where it is, which request type
or module it serves, and the proposal: **keep** (unchanged), **extend** (the same file or
function grows; behaviour stays compatible), or **replace** (a new card takes over after review;
the old file stays until the switch PR). Line numbers are from that commit.

Request types: **T1** random question / definition, **T2** lecture or file, **T3** problem with
many references, **T4** mental health; **EX** exam module; **SC** scheduling.

---

## 1. Prompt files (`src/ai/prompts/`)

| File | Serves | Decision | Why |
|---|---|---|---|
| `general_knowledge.md` (16 lines) | T1 small talk (ADR 0006) | **keep** | Off-topic small talk is a different job from teaching a concept: 80 words, no levels needed beyond language. Only line 1 ("for university students") should become level-neutral when `learner_level` lands. |
| `explain_general.md` (8 lines) | T1 concept, no files | **replace** by `protocols/general_question.md` | 8 lines + the whole `chat_protocol.md` appended (≈ 1,400 tokens) is too long for free models and has no age levels. The new card keeps the CHT-10 pass table. Line 8 ("If the request is not about studying …") is obsolete since the `general` route exists. |
| `chat_protocol.md` (82 lines) | T1, T2 one question | **keep** for `answer_with_sources.md`; **extend** later | Its pass table (lines 45–60) is the model for every new card's checks and must stay in step with `answer_quality.py`. Section 5 (lines 62–82, teacher + supporter) is reused in spirit by `support_stressed` and the "Student mood" lines. For new cards, its rules move into the compact `protocols/_rules.md` (framework section 10) so they are not sent twice. |
| `answer_with_sources.md` (11 lines) | T2 one question | **keep** | S04 stays today's behaviour. Add `kind` / `flagged` attributes to its `<source>` tags only (same wrapping code). |
| `guided_tutor.md` (36 lines) | T1/T2/T3 step by step (CHT-14) | **keep** as the fallback and for guided mode without files; **extend** its ideas into `lesson_unit.md` and `solve_turn.md` | Its rules (one step + one question, hint → partial → full only after two attempts or when asked, never graded work, lines 17–23) are exactly right and are kept in the new cards. Line 32 forbids LaTeX, which is out of date since ADR 0013 (KaTeX renders `$$…$$`): fix in a small separate PR. |
| `support.md` (37 lines) | T4 stressed | **replace** by `protocols/support_stressed.md` | Keeps every voice rule (bạn/mình, no clichés, situations, ≤ 80 words) and adds level blocks, urgency, multi-turn listening, the trusted-adult rule and AI disclosure for children. University wording unchanged. |
| `exam_protocol.md` (68 lines) | EX (all AI steps) | **keep** | Shared quality bar for exam prompts (`exams.service._prompt`, service.py:108). Proposal: append only the relevant sections per prompt (grading: sections 5–6) to save ≈ 650 tokens per grading call. |
| `grade_essay.md` (13 lines) | EX essays (EXM-24) | **replace** by `protocols/exam_grade_essay.md` | Adds evidence quotes, quarter steps, level leniency, explicit length-bias rule (R19). Output stays `EssayGrade` (+ optional `evidence`). |
| `grade_short_answer.md` (10 lines) | EX short answers (EXM-09) | **keep** | Rules-first grading already sends only unclear cases; fine for every model. |
| `generate_questions.md` (22 lines) | EX (EXM-03) | **keep, do not touch** | Open PR #54 rewrites its MC rules. `exam_supervise` runs after it instead of changing it. |
| `recheck_answer.md`, `explain_why.md`, `reword_questions.md` | EX (EXM-17, EXM-22, EXM-18) | **keep** | Work as designed; `exam_supervise` reuses `recheck_answer`'s idea (judge only against the passage). |
| `parse_tasks.md` (14 lines) | SC (DSH-05, CHT-02) | **keep**, used by `schedule_interview` | Parsing answers stays here; the interview only adds the "which slot next" logic in code. |
| `parse_exam.md`, `chat_intent.md` | SC / EX from chat | **keep** | ADR 0008 / EXM-15 flows unchanged. |
| `route.md` (28 lines) | all (router) | **keep**, small **extend** later | The router keeps choosing routes; protocols choose how to answer a route. Line 1 says "for university students": make level-neutral with `learner_level`. |
| `web_answer.md` | T1 web (ADR 0011) | **keep** | Unchanged; on for every level (lead, Q3). |
| `summarize_file.md`, `analyze_file.md` | library (LIB-08) | **keep**; **reuse** | `analyze_file`'s stored `terms` with pages are the code fallback for a lesson plan (file_lesson.md section 5). |
| `read_handwriting.md` | LIB-13, EXM-25 | **keep**; add a sibling | Diagrams become one `[diagram: …]` line; T3 needs boxes and arrows → proposed `read_diagram.md` (guided_solve.md section 4). |

## 2. Orchestrator (`src/orchestrator/`)

| Code | Serves | Decision | Why |
|---|---|---|---|
| `pipeline.route_request` (pipeline.py:91–171) | all | **keep** | Injection → crisis → rules → LLM → defaults is the right order; protocols plug in after it. Crisis stays first (pipeline.py:114–118). |
| `pipeline.run` (pipeline.py:188–237) | all | **extend** | Add `urgency(ctx)` and `select_protocol(ctx)` before `HANDLERS[...]` (framework section 5); add `learner_level` to `Context`. |
| `Context` (pipeline.py:66–83) | all | **extend** | New fields: `level`, `urgency`, `lesson` (the `LessonState` row or None). |
| `HANDLERS` (pipeline.py:174–185) | all | **extend** | Same route keys; `answer_question` delegates to the selected card. |
| `handlers.answer_question` (handlers.py:112–188) | T1, T2 | **extend** | Becomes the dispatcher for `general_question` / `answer_with_sources` / `file_lesson` / `cram_review` / `guided_solve`. Its file-scope rule (ADR 0010, lines 124–140) is kept as is. |
| `handlers.compose_answer` (handlers.py:301–375) | T1, T2 | **keep**; pattern **reused** | The write → check → one rewrite → keep-the-better loop (lines 351–375) is the model for every card (framework section 8). Rewrite moves to the hard tier in Branch B. |
| `handlers.compose_guided` / `guided_answer` (handlers.py:411–470) | CHT-14 | **keep** as fallback | New cards use the same loop with their own check function. |
| `handlers.support` / `support_request` (handlers.py:238–278) | T4 | **extend** | Add level, urgency, support turns and the real-help flag to the data lines; switch the prompt to `support_stressed`. `_upcoming` (lines 220–235) already sends titles and dates only. |
| `handlers.general` (handlers.py:578–604) | T1 small talk, T4 crisis/support, dates | **keep** | Crisis fixed text (lines 585–588) stays code-only. |
| `handlers.plan_by_chat`, `chat_action`, `progress_answer` (handlers.py:607–773) | SC | **extend** `plan_by_chat` only | Insert `missing_slots` → `schedule_interview` before the canned `parsed.question` (line 641) and before `NO_COURSE`. Chat actions unchanged (ADR 0008). |
| `handlers._exam_card` (handlers.py:776–789) | EX from chat | **keep** | `propose_exam` tool wraps it. |
| `handlers._sources_block` (handlers.py:62–68) | T2, T3 | **extend** | Add `kind`, `lines` and `flagged` attributes (framework section 6). |
| `handlers._opening_passages` (handlers.py:84–109) | T2 | **keep**, reused | Start of a file when nothing named matches (S28). |
| `handlers.REVEAL` (handlers.py:396–400) | CHT-14, T3 | **keep**, reused | "Student asked for the full solution" line in `solve_turn`. |
| `rules.py` route rules (rules.py:22–88) | all | **keep** | New word lists (`LESSON_WORDS`, `REVIEW_WORDS`, `PROBLEM_WORDS`, `DEFINE_WORDS`) live in `protocols.py`, not in the router, so routing accuracy (eval) is unaffected. |
| `rules.asks_to_be_taught` / `TEACH_PATTERNS` (rules.py:131–140) | CHT-14, T2 | **keep**, reused | One of the `file_lesson` triggers. |
| `rules.asks_for_files` (rules.py:91–95) | T2 | **keep**, reused | File scope for every card. |
| `rules.answers_last_question` (rules.py:182–188) | quiz in chat | **keep** | Unit quizzes use buttons (a `unit_quiz` part), so letters typed in chat are rarer; the rule still helps. |
| `memory.py` (whole file) | all | **keep** | Budgets (lines 23–29) fit the token plan. Lessons need the guided budget (16 messages / 9,000 characters). |
| `next_steps.teacher_replies` / `topic_of` (next_steps.py:37–78) | T1, T2 | **keep**, reused | Chips after answers; `topic_of` names the term for `term_bold` and the revisit topic. |
| `messages.py` (fixed texts) | all | **extend** | New fixed texts: level-aware crisis and fallback (support_stressed.md section 11), interview templates, `revisit_offer`, `lesson_no_files`, diagnostic chips. |

## 3. Safeguards (`src/safeguards/`)

| Code | Serves | Decision | Why |
|---|---|---|---|
| `wellbeing.detect_mood` / `CRISIS` / `STRESSED` (wellbeing.py:10–49) | T4 | **keep** | Keyword rules, no AI, crisis wins. Add `PERSISTENT` word list (support_stressed.md section 4) in the same file. |
| `wellbeing.detect_situation` (wellbeing.py:52–60) | T4 | **keep** | Data line "Situation (from code)". |
| `answer_quality.check_answer` (answer_quality.py:71–97) | T1, T2 | **keep**, reused | `check_general` calls it, then adds level rules. |
| `answer_quality.check_guided` (answer_quality.py:103–122) | CHT-14 | **keep**, reused | Base of `check_solve_turn`. |
| `answer_quality` helpers (`_has_check_question` :49, `word_overlap` :43, `_EXAM_TIP` :28) | all | **reuse** | Shared by the new checks (`ends_with_question`, `no_leak`, `exam_tip`). |
| `policy.is_cheating_request`, `asks_web_for_graded_work`, `_GRADED` (policy.py:9–63) | all, T3 | **keep**, reused | `_GRADED` words feed the T3 integrity flag. |
| `injection.scan_text` / `is_flagged` (injection.py:43–56) | all | **keep**; **extend use** | Proposed: also scan model outputs of cards that read flagged chunks (S29). |
| `protocol_checks.py` | all cards | **new** | One check function per card (framework section 8). |

## 4. Planner, exams, progress (services the tools wrap)

| Code | Serves | Decision | Why |
|---|---|---|---|
| `scheduler.free_hours_before`, `risk_level` (scheduler.py:658–686) | urgency | **keep**, reused | Urgency is computed from them; no AI. |
| `scheduler.day_free_timeline`, `check_move`, `MIN_SESSION_MIN` (scheduler.py:726, :689, :26) | SC, revisit | **keep**, reused | Revisit and study-session slots. |
| `planner.service.today_view` (service.py:727) | T4, urgency | **keep**, reused | `DeadlineInfo` list for `get_deadlines`. |
| `planner.service.weak_topics`, `next_suggestion` (service.py:957, :918) | T2, T4, revisit | **keep**, reused | Weak-topic input. |
| `planner.service.parse_tasks`, `task_card`, `generate_plan` (service.py:815, :843, :395) | SC | **keep**, wrapped | `propose_tasks`, `propose_plan`. |
| `planner.chat_actions.match_tasks` (chat_actions.py:180) | urgency | **keep**, reused | `linked_task` uses it. |
| `exams.service.grade_essay` (service.py:811) | EX | **extend** | Prompt name + `check_essay_grade`. |
| `exams.service.generate_questions` / `_valid` (service.py:215, :203) | EX | **extend** | Call `exam_supervise` after `_valid`. Not in PR #54's diff (it only changes the prompt file and eval cases). |
| `exams.checks` (structure_problem :14, support_ratio :44, is_supported :55, dedupe_key :67, best_sentence :114) | EX, T2 | **keep**, reused | Unit quiz and plan checks reuse them. |
| `exams.fallback.build_questions` (fallback.py:91) | EX, T2 | **keep**, reused | Quiz and cram fallback. |
| `exams.grading.grade_objective`, `weighted_credit` (grading.py:28, :127) | EX, T2 | **keep** | Deterministic grading stays code. |
| `progress.service.topic_mastery`, `course_readiness`, `week_progress` (progress/service.py:82, :107, :58) | tools | **keep**, wrapped | Input tools. |
| `library.service.file_summary` / stored analysis terms (library/service.py:433, :474) | T2 | **keep**, reused | Plan fallback and "which part first?" chips. |

## 5. ADRs and ideas this work depends on

| Doc | Decision | Relation |
|---|---|---|
| ADR 0006 general questions | `general` route, small talk ≤ 80 words | **keep**; `general_question` is for study concepts only |
| ADR 0008 chat actions | the chat proposes, the student confirms | **keep**; every W tool returns a card |
| ADR 0009 guided tutor | toggle, memory, solution only after a try | **keep**, extended by `file_lesson` and `guided_solve` |
| ADR 0010 files only when asked | the library is searched only when attached or named | **keep**; all file-scope rules reuse it |
| ADR 0011 web search | topic-only queries, results as data | **keep** |
| ADR 0012 student's own key | the student's client first in the chain | **keep**; cards must work on any model (framework section 1) |
| ADR 0013 math in chat | `$$…$$` renders | new cards allow math; `guided_tutor.md` line 32 is stale |
| ADR 0014 chat streaming | text answers stream; a rewrite replaces | text cards stream; JSON cards do not (plans are not shown anyway) |
| IDEA-001 Phase 4 tool registry | read/write tools, confirm cards, ≤ 3 tool calls | **designed** in [tools.md](tools.md); not started in code |
| IDEA-004 teacher + supporter | mood keywords, crisis code-only | **keep**, extended by `support_stressed` |

## 6. Gaps found while reading (not bugs to fix here; for the lead)

1. No school-level field: `User.school_year` is university years 1–8 (schemas.py:236). The
   audience decision needs `learner_level` (lead, Q1: inferred by the AI, corrected by a chip; added in v1.17).
2. Every chat prompt says "for university students" in line 1 (answer_with_sources, explain_general,
   general_knowledge, route, web_answer, analyze_file).
3. `.py` and other code files cannot be uploaded (schemas.py:36), so T3's `demo.py` example cannot
   happen today. Lead (Q12): allowed in v1.17; library and `read_diagram` PR by Agent 1.
4. `guided_tutor.md:32` forbids LaTeX although ADR 0013 renders it, and with `web_answer.md` and two
   `answer_quality` rules it pushes math into code blocks (lead's first test, Q17):
   [math-and-markdown.md](math-and-markdown.md).
5. Unit-quiz answers have nowhere to go: `TopicMastery` is built from exam attempts only. Lead (Q6): they count; v1.17 adds `LessonAnswer` and the progress service will read it.
6. One confirm for two writes (task + session) was an open IDEA-001 question. Lead (Q5): option A, two presses with existing cards.
