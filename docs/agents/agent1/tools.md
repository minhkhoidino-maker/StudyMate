# Tools: input and output contracts (IDEA-001 Phase 4 design)

IDEA-001 Phase 4 ("tool registry") is **not started**. This is the design the cards in
[protocols/](protocols/) assume. The input/output models are in schema v1.17 (branch
`lead/schema-teaching-protocols`) except `ToolCall` / `ToolResult`, which wait until the registry
code is written (no code uses them yet).

## 1. Principles

1. **Tools wrap existing services.** No new business logic in a tool; it calls the same service
   function the REST endpoint calls, with `user` from the session (AGENTS.md 5.2: only rows where
   `user_id == user.id`).
2. **Read tools (R)** return data to code, which puts it into the prompt as tagged data.
3. **Write tools (W)** never write. They return an `ActionCard`; the student's button press calls
   the normal endpoint (api.md "Action cards", ADR 0008, AGENTS.md 6.9). "Write" means "proposes a
   write".
4. **Code calls the tools, not the model** (rules first, the house style; IDEA-001 open question 1
   answered "rules first"). Each card lists the tools it may use; the protocol runner calls the read
   tools it needs **before** the model call. The model never names a tool. If the lead later wants
   model-chosen tools, the same registry supports it: the model returns a `ToolCall` (JSON, validated
   against `schemas.py`, IDEA-001 open question 2), code checks it is allowed for the current card
   and that it is not a write, and runs at most **3** per message (IDEA-001 plan).
5. **Same results for every model.** Tool outputs are plain schemas; no provider function calling.
6. Every tool call is counted in `RequestLog` (new counter `tool_calls`) and shown by the UI as a
   "tool running" state (see [message-parts.md](message-parts.md)).

## 2. Registry shape (proposal)

In `src/orchestrator/tools.py` **(new)**:

```python
TOOLS: dict[str, ToolSpec] = {
    "search_files": ToolSpec(kind="read", input=SearchFilesInput, output=list[SearchHit],
                             run=_search_files, confirm=False),
    ...
}
```

`ToolSpec` is code configuration (like `HANDLERS`), not app data, so it may live in the
orchestrator; its **input and output models** live in `schemas.py` (AGENTS.md section 4). Proposed
schemas: `ToolCall {name, args}`, `ToolResult {name, ok, data, error_code}`, and the input models
listed below.

## 3. Read tools (input tools)

| Name | Input (typed) | Output | Wraps (file:line) | Used by |
|---|---|---|---|---|
| `search_files` | `query: str`, `file_ids: list[int] \| None`, `top_k: int = RETRIEVAL_TOP_K`, `per_file: bool = False` | `list[SearchHit]` (score ≥ `RETRIEVAL_MIN_SCORE` only) | `retrieval.search.search` (search.py:85); `per_file=True` loops over `file_ids` (guided_solve) | general (button), file_lesson, cram_review, guided_solve |
| `list_files` | `course_id: int \| None`, `ready_only: bool = True` | `list[{id, name, course_id, pages}]` (names only, no text) | `library.service.list_files` (library/service.py:124) | file_lesson (S28 chips), guided_solve |
| `get_file_terms` | `file_id: int` | `list[{term, definition, page}]` | `library.service.file_cheat_sheet` (library/service.py:500) | lesson plan fallback, "which part first?" chips |
| `list_courses` | – | `list[Course]` | `courses.router.list_courses` logic (courses/router.py:40) | schedule_interview |
| `list_tasks` | `open_only: bool = True` | `list[Task]` | `planner.service.list_tasks` (planner/service.py:274) | schedule_interview, urgency |
| `get_deadlines` | `days: int = 7` | `list[DeadlineInfo]` (title, deadline, hours_left, free_hours, risk) | `planner.service.today_view(...).deadlines` (planner/service.py:727) | support_stressed, cram_review, guided_solve, offer_revisit |
| `get_urgency` | `text: str`, `task_id: int \| None`, `file_ids: list[int]` | `Urgency` **(new schema)** | `protocols.urgency` **(new)** using `scheduler.free_hours_before` / `risk_level` (scheduler.py:658, :680) and `chat_actions.match_tasks` (chat_actions.py:180) | every teaching card, support |
| `show_plan` | – | `StudyPlan` | `planner.service.current_plan` (planner/service.py:445) | schedule_interview |
| `get_free_time` | `on_date: date`, `min_minutes: int = 30` | `list[{start, end}]` (local wall-clock) | `scheduler.day_free_timeline` (scheduler.py:726) with `planner.service.planner_slots` (:72) and existing sessions | offer_revisit, schedule_interview, cram wrap |
| `get_progress` | `week_start: date \| None` | `WeekProgress` | `progress.service.week_progress` (progress/service.py:58) | (chat progress answer exists, handlers.py:726) |
| `get_topic_mastery` | – | `list[TopicMastery]` | `progress.service.topic_mastery` (progress/service.py:82) | file_lesson, cram_review, offer_revisit |
| `get_weak_topics` | `threshold: float = 0.6` | `list[str]` | `planner.service.weak_topics` (planner/service.py:957) | cram_review, support_stressed, offer_revisit |
| `get_readiness` | – | `list[CourseReadiness]` | `progress.service.course_readiness` (progress/service.py:107) | cram_review (pick the weakest topics of the test's course) |
| `get_exam_results` | `exam_id: int \| None`, `last: int = 5` | `list[AttemptResult]` (score, per-topic, wrong questions' topics) | `exams.service.list_attempts` (exams/service.py:1078) + `attempt_result` (:1047) | offer_revisit (weak after an attempt), cram_review |
| `get_lesson_state` | `conversation_id: int` | `LessonState \| None` **(new)** | new table, owner-only | file_lesson, cram_review, guided_solve, offer_revisit |
| `get_lesson_terms` | `course_id: int \| None` | `list[UnitTerm]` from the student's lessons | new, reads `LessonState` rows | guided_solve (known concepts) |

Privacy for all read tools: outputs go into prompts only as titles, dates, numbers and topic names;
never e-mails, names, other users' rows or whole files (AGENTS.md 6.6). For child levels, also no
course teacher names or school names (R26).

## 4. Write tools (output tools; every one returns a confirm card)

| Name | Input (typed) | Returns card | Button → endpoint (exists unless marked) | Wraps (file:line) | Used by |
|---|---|---|---|---|---|
| `propose_tasks` | `text: str` (parsed) **or** `tasks: list[TaskCreate]` | `task_confirm` `{tasks, warnings}` | "Save" → `POST /tasks` per task, then `POST /plans/generate` | `planner.service.parse_tasks` (planner/service.py:815) + `task_card` (:843) | schedule_interview, cram (stated deadline), guided_solve, offer_revisit (option A) |
| `propose_plan` | – | `plan_preview` `{plan}` (accepted = false) | "Add to schedule" → `POST /plans/{id}/accept` | `planner.service.generate_plan` (planner/service.py:395) | schedule_interview |
| `propose_session` | `task_id: int`, `on_date: date`, `start: time`, `end: time` | `session_create` **(new type)** `{task_title, session: SessionCreate, warnings}` (editable day/time) | "Hẹn / Add" → `POST /sessions` (exists, api.md: `SESSION_CONFLICT` 409 when the time breaks a rule) | `planner.service.create_session` (planner/service.py:657) is what the button reaches; the tool pre-checks the slot with `scheduler.check_move`-style rules (scheduler.py:689) | schedule_interview, cram wrap, offer_revisit (option B) |
| `propose_exam` | `text: str` **or** `exam: ExamCreate`, `quiz: bool = False` | `exam_settings` `{exam, warnings, quiz}` | "Create" → `POST /exams`; quiz: "Start" → `POST /exams` + `POST /exams/{id}/attempts` | `exams.service.parse_exam_request` (exams/service.py:1539) via `handlers._exam_card` (handlers.py:776) | file_lesson wrap, cram wrap |
| `propose_revisit` | `topic: str`, `slot: {on_date, start, end} \| None`, `task_id: int \| None`, `course_id: int \| None`, `deadline: datetime \| None` | `task_confirm` with a `self_study` task "Ôn lại: <topic>" (option A) | A (chosen by the lead, Q5): existing "Save" → `POST /tasks`, then the plan preview | `propose_tasks` | offer_revisit |
| `propose_task_change` (existing behaviour, named for completeness) | `ChatTaskIntent` | `task_update` / `task_delete` / `session_change` / `task_pick` | api.md rows (exist) | `handlers.chat_action` (handlers.py:667) | ADR 0008 flows |

Write-tool rules:

- A W tool may run only when the current card lists it **and** code (not the model) decided the
  values: slots from `missing_slots`, dates from `quick_add.parse_fields`, slots from the scheduler.
- The card's `warnings` show every guessed or default value (EXM-15: never silently changed).
- One card per response. If a turn would need two cards (e.g. a task and a session), option A
  chains them through the existing "Save → plan preview" path instead.
- A declined card is remembered only where a card says so (`revisit_declined_at`).

## 5. Internal state tool (no confirm, justified)

| Name | Input | Output | Why no confirm |
|---|---|---|---|
| `save_lesson_state` | `LessonState` | – | It stores the conversation's own lesson progress, like storing a chat message (the chat service already stores every message without a button). It never changes tasks, plans, exams or files (AGENTS.md 6.9 covers those). Deleting the chat deletes it (AGENTS.md 10). Private chats: not stored. |
| `save_lesson_answers` | `list[LessonAnswer]` | – | The student's own graded quiz answers (they pressed the answer buttons, like answering an exam question). They count toward topic mastery and readiness (lead, Q6). |
| `save_learner_level` | `level: LearnerLevel`, `source: inferred` | – | Lead's decision (Q1): the AI's guess is saved on the account and a chip lets the student correct it; it only changes wording. Never overwrites `source = student`. |

## 6. Which card may use which tool

| Card | Read tools | Write tools |
|---|---|---|
| general_question | (button) `search_files` | – |
| file_lesson | `search_files`, `list_files`, `get_file_terms`, `get_topic_mastery`, `get_lesson_state`, `get_urgency` | `propose_exam`, `propose_revisit` |
| cram_review | `get_urgency`, `get_deadlines`, `get_weak_topics`, `get_topic_mastery`, `get_readiness`, `get_exam_results`, `search_files`, `get_lesson_state` | `propose_exam` (quiz), `propose_session`, `propose_tasks` (stated deadline) |
| guided_solve | `search_files` (per file), `get_lesson_terms`, `get_deadlines`, `get_urgency` | `propose_tasks`, `propose_revisit` |
| support_stressed | `get_deadlines`, `get_weak_topics`, `get_urgency` | – (chips start other cards) |
| exam_grade_essay | – (data from the exam service) | – |
| exam_supervise | – (data from the exam service) | – |
| schedule_interview | `list_courses`, `list_tasks`, `show_plan`, `get_free_time` | `propose_tasks`, `propose_plan`, `propose_session` |
| offer_revisit | `get_lesson_state`, `get_topic_mastery`, `get_weak_topics`, `get_exam_results`, `get_free_time`, `get_deadlines` | `propose_revisit` |
| infer_level | `list_courses` (names only) | – (internal `save_learner_level`) |

## 7. Errors

A tool returns `ToolResult(ok=False, error_code=...)` with the service's `AppError` code
(`NOT_FOUND`, `NO_COURSE`, `FILE_NOT_READY`, `SESSION_CONFLICT`, …; api.md). The card then uses its
fallback text; the chat never shows a stack trace and never retries a write.
