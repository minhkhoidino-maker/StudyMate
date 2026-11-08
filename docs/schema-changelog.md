# Schema changelog

Every change to `src/models/schemas.py` gets a row here, in the same PR (reviewed by the lead).
Newest first.

## v1.4, 2026-11-08: customizable class buffer and daily rest intervals

| Change | Why (use case) |
|---|---|
| `RestInterval {start, end}` | Model representing customizable daily rest intervals (e.g. 11:00-13:00, 17:00-19:00) with `end > start` validation |
| `StudyPreferences.class_buffer_hours: float` (default `2.0`, 0-6h) | Configurable buffer gap around registered class times in auto-scheduling (SET-02) |
| `StudyPreferences.daily_rest_intervals: list[RestInterval]` | Configurable rest windows excluded from auto-planning (SET-02) |
| `StudyPreferencesUpdate` updated with `class_buffer_hours`, `daily_rest_intervals` | PATCH body for updating study preferences (SET-02) |

## v1.3, 2026-11-07: manual calendar session management

| Change | Why (use case) |
|---|---|
| `SessionCreate {task_id, on_date, start, end, locked}` | Manually create individual study sessions directly from the calendar |

## v1.2, 2026-10-26 (lead): exam I/O and progress views

Additions only; nothing renamed or removed. Marked `# v1.2` in the code.

| Change | Why (use case) |
|---|---|
| `GeneratedQuestionBatch {questions}` | One validated LLM call per batch of questions instead of one call per question (EXM-03) |
| `QuestionCreate` | Write your own question (EXM-05) |
| `ShortAnswerGrade {credit, reason, confidence}` | Validated LLM output for short-answer grading (EXM-09) |
| `DayProgress`, `WeekProgress` (+ `streak_days`) | Planned vs actual hours, streak (PRG-01, DSH-06) |
| `TopicMastery` | Topic grid, `accuracy=None` below 3 answers (PRG-02) |
| `CourseProgress` | Course cards (PRG-03) |
| `QuickAdd {text}`, `ParsedTasks {tasks, question}` | Quick add and plan by chat: parsed tasks or one clarifying question (DSH-05, CHT-02) |
| `StudySuggestion` | "What should I study now?" (DSH-03) |
| `User.save_chat_history` (+ `UserPublic`, `UserUpdate`, column `users.save_chat_history`) | Privacy toggle (SET-05) |
| `NotificationPreferencesUpdate` | PATCH body without `user_id` (SET-04) |
| `EmailChange {new_email, password}` | Email change needs the password (ACC-07) |
| `AccountDelete {confirm}` | Delete my data after typing DELETE (ACC-10) |
| `ALLOWED_FILE_TYPES` + png/jpg/jpeg/webp, `IMAGE_FILE_TYPES`, `StoredFile.ocr_confidence` (+ column), `OcrResult {text, confidence}` | Photos of handwritten notes read by Gemini (LIB-13) |
| `Response.decided_by` | Show rules vs LLM in the "Why this answer?" panel (CHT-11) |

## v1.1, 2026-10-25 (lead): initial implementation of Schemas.pdf v1.0

All v1.0 models and fields are kept with the same names. Additions are marked `# v1.1` in the code.

| Change | Why (use case) |
|---|---|
| Plain-string fields → enums: `Language`, `Theme`, `Difficulty`, `MessageRole`, `FeedbackReason`, `NotificationType` | Only listed values were allowed anyway; enums make that checked |
| `Response.action: dict` → `ActionCard {type, payload}` + `ActionType` enum | Frontend needs to know which card to render (CHT-02, EXM-15, DSH-05) |
| `User`: `school_year`, `study_goal`, `weekly_target_hours`, `onboarding_done`, `is_demo` | ACC-06 step 3, ACC-07, returning users skip onboarding, ACC-08 |
| `UserPublic` | API must never return `password_hash` |
| `StudyPreferences`: `preferred_start`, `preferred_end` | SET-02 "preferred study times" |
| `NotificationPreferences` (new) | SET-04 |
| `Task`: `optional`, `created_at` | SCH-05 "mark a task optional" |
| `StudySession.score` | SCH-11 shows the score with the reason |
| `StudyPlan.accepted` | SCH-04 preview vs accepted plan |
| `StoredFile`: `course_id`, `error`, `page_count` | Chunk metadata "course" (R3); "No text found" (LIB-02) |
| `Chunk`: `chunk_index`, `flagged` | Order inside a file; LIB-03 per-passage flag |
| `Source.snippet`, `SearchHit` | CHT-03 highlight; LIB-06 result rows |
| `Question`: `position`, `topic`; validator for MC/TF | EXM-08 per-topic score, PRG-02; EXM-03 checks |
| `Exam`: `course_id`, `status` + `ExamStatus` | Exam cards show course; EXM-03 "saved as draft" |
| `Answer`: `flagged`, `grade_reason` | EXM-06 flag; EXM-09 one-line reason |
| `Request.explain_level` + `ExplainLevel` | CHT-10 |
| `Response`: `quick_replies`, `conversation_id`, `message_id` | CHT-04 chips; CHT-09 feedback needs the message id |
| `Message.action`, `Notification.dedupe_key` | Re-render cards; NTF-02 no duplicates |
| `RouteDecision`, `RequestLog`, `SafetyEvent`, `SafetyKind` | R5 routing evidence, R8 evaluation logs, R7 red-team log |
| Input models: `UserCreate/Update`, `LoginRequest`, `CourseCreate/Update`, `FreeSlotCreate`, `TaskCreate/Update`, `SessionUpdate`, `FolderCreate`, `StoredFileUpdate`, `ExamCreate`, `AnswerSubmit`, `ChatSend`, `ConversationUpdate`, `StudyPreferencesUpdate`, `PasswordForgot`, `PasswordReset`, `QuestionUpdate` | API bodies; "never invent data shapes" covers inputs too |
| View models: `TodayView`, `DeadlineInfo`, `RiskLevel`, `PageText`, `FileSummary`, `PagedItem`, `StorageUsage`, `QuestionPublic`, `TopicScore`, `AttemptResult`, `GeneratedQuestion` | Endpoint outputs in docs/api.md; `QuestionPublic` hides answers during an exam |
| Validators: free slot (exactly one of weekday/on_date, end > start), task deadline in future + timezone, credit ∈ {0, 0.5, 1}, rating ≠ 0, file type allowed, hex color | Rules from the spec, checked automatically |
| All models extend `Schema` (`from_attributes=True`, `extra="forbid"`) | Convert from DB rows; reject unknown fields |

Not yet defined (owners add them by schema PR before building): `WeekProgress`, `TopicMastery`,
`CourseProgress` (PRG-01..03), flashcards (EXM-14), highlights/notes (LIB-12).
