# API contract

Base URL: `/api/v1`. JSON, snake_case. All bodies and responses are models from
`src/models/schemas.py` (names below). Interactive docs while the backend runs:
http://localhost:8000/docs. Frontend types are generated from it (`npm run gen:types`).

**Rule:** a new or changed endpoint must be added here in the same PR. Status: ✅ built,
🟡 stub (returns 501 `NOT_IMPLEMENTED`), ⬜ not created yet.

## Conventions

- **Auth:** cookie `sm_session` (httpOnly, SameSite=Lax), set by sign-up/sign-in. Every endpoint
  except those marked *public* needs it; missing/expired → `401 UNAUTHORIZED`.
- **Ownership:** a user only sees their own rows (plus shared library files). Someone else's id → `404`.
- **Create** → `201` + object. **Update** = `PATCH` with `XUpdate` (only sent fields change) → `200`.
  **Delete** → `204`. Lists return a JSON array (no pagination in MVP; max 500 rows).
- **Datetimes** ISO 8601 with offset (`2026-10-31T23:59:00+07:00` accepted, returned as UTC `Z`).
  `date` = `YYYY-MM-DD`, `time` = `HH:MM` (local, APP_TIMEZONE).
- **Errors** always:
  ```json
  {"error": {"code": "EMAIL_TAKEN", "message": "This email is already registered", "details": null}}
  ```
- **Demo account** (ACC-08): every non-GET request → `403 DEMO_READ_ONLY`, except chat and exam attempts.

## Error codes

| Code | HTTP | When |
|---|---|---|
| VALIDATION_ERROR | 422 | Body/query fails schema validation (`details` = list of `{field, msg}`) |
| UNAUTHORIZED | 401 | No/expired session |
| INVALID_CREDENTIALS | 401 | Wrong email or password (one generic message, ACC-02) |
| ACCOUNT_LOCKED | 423 | 5 failed sign-ins, locked 5 min |
| EMAIL_TAKEN | 409 | Sign-up with existing email |
| NOT_FOUND | 404 | Missing or not yours |
| DEMO_READ_ONLY | 403 | Write attempt on demo account |
| GUEST_DISABLED | 403 | Guest sign-in while `GUEST_ENABLED=false` |
| NO_COURSE | 409 | Planning/task creation with no course (ACC-06) |
| SLOT_CONFLICT | 409 | Weekly free slot overlaps a class slot (SCH-03) |
| INVALID_TOKEN | 400 | Password reset link unknown, used or expired (ACC-05) |
| MOVE_REJECTED | 409 | Session drag breaks a rule (`details.reason`) (SCH-09) |
| FILE_TYPE_NOT_ALLOWED | 415 | Not pdf/docx/pptx/txt/md/png/jpg/jpeg/webp, or an image whose signature is not a real image |
| FILE_TOO_LARGE | 413 | > 20 MB |
| QUOTA_EXCEEDED | 413 | User storage full (LIB-09) |
| FILE_NOT_READY | 409 | File still processing / failed |
| NOT_ENOUGH_CONTENT | 422 | Sources too short for N questions (EXM-01) |
| EXAM_EMPTY | 409 | Publishing an exam with 0 questions (EXM-04) |
| ATTEMPT_SUBMITTED | 409 | Changing a submitted attempt (also when a timed attempt ran out) |
| ATTEMPT_NOT_SUBMITTED | 409 | Result or retry requested before submit |
| RATE_LIMITED | 429 | Too many guest sign-ups from one address (`GUEST_PER_HOUR`) or chat messages per minute (`CHAT_PER_MINUTE`); `details.retry_after_s` |
| LLM_UNAVAILABLE | 503 | AI timeout/quota/network after retry (UI shows fallback message) |
| LLM_BAD_OUTPUT | 502 | AI output invalid after retry |
| NOT_IMPLEMENTED | 501 | Stub endpoint |

## Auth & account (owner: lead)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /auth/signup *public* | UserCreate → UserPublic 201 + cookie | ACC-01 | ✅ |
| POST | /auth/signin *public* | LoginRequest → UserPublic + cookie | ACC-02, ACC-04 | ✅ |
| POST | /auth/guest *public* | – → UserPublic 201 + 7-day cookie; new writable account with sample courses, tasks, free slots | ACC-11 | ✅ |
| POST | /auth/signout | – → 204, cookie cleared | ACC-03 | ✅ |
| GET | /auth/me | – → UserPublic | ACC-02 | ✅ |
| PATCH | /auth/me | UserUpdate → UserPublic | ACC-07, SET-03 | ✅ |
| POST | /auth/password/forgot *public* | PasswordForgot → 202 (always the same answer; link written to the server log, no mail server in the MVP) | ACC-05 | ✅ |
| POST | /auth/password/reset *public* | PasswordReset → 204 (single use, 30 min; signs out every session) | ACC-05 | ✅ |
| POST | /auth/demo *public* | – → UserPublic + cookie (read-only demo student; 404 until `python -m src.seed --demo`) | ACC-08 | ✅ |
| POST | /auth/email | EmailChange → UserPublic (needs the password) | ACC-07 | ✅ |
| GET | /account/export | → application/zip (data.json + original files) | ACC-10 | ✅ |
| POST | /account/delete | AccountDelete `{"confirm": "DELETE"}` → 204, cookie cleared; removes files, chunks, index rows, logs | ACC-10 | ✅ |
| GET / PATCH | /settings/study-preferences | – / StudyPreferencesUpdate → StudyPreferences | SET-02 | ✅ |
| GET / PATCH | /settings/notification-preferences | – / NotificationPreferencesUpdate → NotificationPreferences | SET-04 | ✅ |

## Courses (owner: member 5)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /courses?include_archived=false | → list[Course] | SET-01 | ✅ |
| POST | /courses | CourseCreate → Course 201 | SET-01, ACC-06 | ✅ |
| PATCH | /courses/{id} | CourseUpdate → Course | SET-01 | ✅ |

## Schedule & dashboard (owner: member 2)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /free-slots | → list[FreeSlot] | SCH-03 | ✅ |
| PUT | /free-slots/weekly | list[FreeSlotCreate] (weekday set) → list[FreeSlot]; replaces all weekly slots (grid paint) | SCH-03, ACC-06 | ✅ |
| POST | /free-slots | FreeSlotCreate → FreeSlot 201 (one-off exception) | SCH-03 | ✅ |
| DELETE | /free-slots/{id} | → 204 | SCH-03 | ✅ |
| GET | /tasks?status=&course_id= | → list[Task] | SCH-02 | ✅ |
| POST | /tasks | TaskCreate → Task 201 | SCH-02, DSH-05 | ✅ |
| POST | /tasks/parse | QuickAdd → ActionCard task_confirm (`payload.tasks`, `warnings`, `question`); saves nothing | DSH-05 | ✅ |
| PATCH | /tasks/{id} | TaskUpdate → Task | SCH-08 | ✅ |
| DELETE | /tasks/{id} | → 204 (also deletes its future sessions) | SCH-08 | ✅ |
| POST | /plans/generate | – → StudyPlan (accepted=false preview, incl. shortfalls) | SCH-04, SCH-05, SCH-07 | ✅ |
| POST | /plans/{id}/accept | – → StudyPlan (accepted=true; replaces future unlocked sessions) | SCH-04 | ✅ |
| GET | /plans/current | → StudyPlan (latest accepted) or 404 | SCH-01 | ✅ |
| GET | /sessions?start=YYYY-MM-DD&end=YYYY-MM-DD | → list[StudySession] of the current plan | SCH-01 | ✅ |
| POST | /sessions | SessionCreate → StudySession (manually create a session) | SCH-01 | ✅ |
| PATCH | /sessions/{id} | SessionUpdate → StudySession | SCH-06, SCH-09, SCH-10 | ✅ |
| DELETE | /sessions/{id} | → 204 (deletes an individual study session) | SCH-01 | ✅ |
| GET | /dashboard/today | → TodayView | DSH-01, DSH-02 | ✅ |
| GET | /dashboard/next | → StudySuggestion (`kind`: session / task / plan / outside_free_time / nothing) | DSH-03 | ✅ |

## Library & retrieval (owner: member 3)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /folders | → list[Folder] | LIB-04 | ✅ |
| POST | /folders | FolderCreate → Folder 201 | LIB-04 | ✅ |
| PATCH | /folders/{id} | FolderCreate → Folder | LIB-04 | ✅ |
| DELETE | /folders/{id}?files=move_to_root\|delete | → 204 | LIB-04 | ✅ |
| POST | /files | multipart `file`, `folder_id?`, `course_id?` → StoredFile 202 (status=processing). Photos (png/jpg/jpeg/webp) are read by the AI; `ocr_confidence` is set, failure without AI = `failed` + Retry | LIB-01, LIB-02, LIB-13 | ✅ |
| GET | /files?folder_id=&course_id=&tag=&shared=false | → list[StoredFile] | LIB-04, LIB-11 | ✅ |
| GET | /files/{id} | → StoredFile | LIB-05 | ✅ |
| PATCH | /files/{id} | StoredFileUpdate → StoredFile | LIB-04, LIB-07 | ✅ |
| DELETE | /files/{id} | → 204 (removes chunks + FTS rows + disk file) | LIB-07 | ✅ |
| GET | /files/{id}/download | → original bytes | LIB-07, LIB-05 | ✅ |
| GET | /files/{id}/pages/{page} | → PageText | LIB-05, CHT-03 | ✅ |
| POST | /files/{id}/retry | → StoredFile 202 | LIB-02 | ✅ |
| GET | /files/{id}/summary | → FileSummary (generated once, cached) | LIB-08 | ✅ |
| GET | /search?q=&course_id=&file_type=&tag=&limit=10 | → list[SearchHit] | LIB-06 | ✅ |
| GET | /storage | → StorageUsage | LIB-09 | ✅ |
| GET | /chunks/{id} | → Source (file, page, snippet; 404 "Source no longer available") | EXM-10, CHT-03 | ✅ |

## Exams (owner: member 4)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /exams | → list[Exam] | EXM-12 | ✅ |
| POST | /exams | ExamCreate → Exam 201 (status=draft, questions generated) | EXM-01–03, EXM-15 | ✅ |
| GET | /exams/{id} | → Exam | EXM-04 | ✅ |
| DELETE | /exams/{id} | → 204 | LIB-10 | ✅ |
| POST | /exams/{id}/duplicate | – → Exam 201 (copy with questions) | LIB-10 | ✅ |
| POST | /exams/{id}/questions | QuestionCreate → Question 201 (own question, edited=true) | EXM-05 | ✅ |
| POST | /questions/{id}/regenerate | – → Question (new question from the same passage) | EXM-04 | ✅ |
| GET | /exams/{id}/questions | → list[Question] (owner review, includes answers) | EXM-04 | ✅ |
| PATCH | /questions/{id} | QuestionUpdate → Question (sets edited=true) | EXM-04 | ✅ |
| DELETE | /questions/{id} | → 204 | EXM-04 | ✅ |
| POST | /exams/{id}/publish | – → Exam (status=ready; EXAM_EMPTY if none) | EXM-04 | ✅ |
| POST | /exams/{id}/attempts | – → Attempt 201 (returns the open attempt if one exists: resume) | EXM-06, EXM-07 | ✅ |
| GET | /attempts/{id}/questions | → list[QuestionPublic] (**no answers**) | EXM-06 | ✅ |
| PUT | /attempts/{id}/answers | AnswerSubmit → Attempt (autosave one answer) | EXM-06, EXM-07 | ✅ |
| POST | /attempts/{id}/submit | – → AttemptResult (grades) | EXM-08 | ✅ |
| POST | /attempts/{id}/retry | – → Exam 201 (missed questions, shuffled) | EXM-11 | ✅ |
| GET | /attempts?exam_id= | → list[Attempt] | EXM-12 | ✅ |
| GET | /attempts/{id}/result | → AttemptResult (only after submit) | EXM-10 | ✅ |

## Chat (owner: lead)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /chat | ChatSend → Response (incl. `decided_by`) | CHT-01–07, CHT-10, EXM-15 | ✅ |
| GET | /chat/suggestions | → list[str] (4 prompts from rules, not the LLM) | CHT-13 | ✅ |
| GET | /conversations?q= | → list[Conversation] (pinned first, newest first) | CHT-08 | ✅ |
| GET | /conversations/{id}/messages | → list[Message] | CHT-08 | ✅ |
| PATCH | /conversations/{id} | ConversationUpdate → Conversation | CHT-08 | ✅ |
| DELETE | /conversations/{id} | → 204 (also deletes its RequestLog rows) | CHT-08 | ✅ |
| POST | /messages/{id}/feedback | Feedback → 204 (upsert) | CHT-09 | ✅ |

### Action cards (`Response.action`)

The chat never changes data itself. It returns a card; the **user's button press calls the normal
module endpoint** with the card's payload. One write path per object.

| `type` | `payload` | Button → endpoint |
|---|---|---|
| task_confirm | `{"tasks": [TaskCreate, ...], "warnings": [str]}` | "Save" → `POST /tasks` per task, then `POST /plans/generate` |
| plan_preview | `{"plan": StudyPlan}` (accepted=false) | "Add to schedule" → `POST /plans/{id}/accept` |
| exam_settings | `{"exam": ExamCreate, "warnings": [str]}` (fields editable on the card) | "Create" → `POST /exams` |
| exam_settings + `"quiz": true` | `{"exam": ExamCreate (5 questions), "warnings": [], "quiz": true}` | "Start" → `POST /exams`, `POST /exams/{id}/publish`, `POST /exams/{id}/attempts`; questions shown one at a time in chat (CHT-06) |

`warnings` holds out-of-range or guessed values to show on the card (EXM-15: never silently changed).

## Notifications (owner: member 5)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /notifications | → list[Notification] (creates due reminders/alerts first; last 30 days, newest first; poll about once a minute) | NTF-01–03 | ✅ |
| POST | /notifications/{id}/read | → 204 | NTF-03 | ✅ |
| POST | /notifications/read-all | → 204 | NTF-03 | ✅ |

## Progress (owner: member 2)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /progress/week?start=YYYY-MM-DD | → WeekProgress (Monday first, `has_data`, `streak_days`) | PRG-01, DSH-06 | ✅ |
| GET | /progress/topics | → list[TopicMastery] (`accuracy` null below 3 answers, last 30 days) | PRG-02 | ✅ |
| GET | /progress/courses | → list[CourseProgress] | PRG-03 | ✅ |

## System

| Method | Path | Response | Status |
|---|---|---|---|
| GET | /health *public* | `{"status": "ok", "llm_provider": "stub"}` | ✅ |
