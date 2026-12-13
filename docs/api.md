# API contract

Base URL: `/api/v1`. JSON, snake_case. All bodies and responses are models from
`src/models/schemas.py` (names below). Interactive docs while the backend runs:
http://localhost:8000/docs. Frontend types are generated from it (`npm run gen:types`).

**Rule:** a new or changed endpoint must be added here in the same PR. Status: ✅ built,
🟡 stub (returns 501 `NOT_IMPLEMENTED`), ⬜ not created yet.

## Conventions

- **Auth:** cookie `sm_session` (httpOnly, SameSite=Lax), set by sign-up/sign-in. Every endpoint
  except those marked *public* needs it; missing/expired → `401 UNAUTHORIZED`.
- **Ownership:** a user only sees their own rows (there is no shared library, ADR 0015). Someone else's id → `404`.
- **Create** → `201` + object. **Update** = `PATCH` with `XUpdate` (only sent fields change) → `200`.
  **Delete** → `204`. Lists return a JSON array (no pagination in MVP; max 500 rows).
- **Datetimes** ISO 8601 with offset (`2026-10-31T23:59:00+07:00` accepted, returned as UTC `Z`).
  `date` = `YYYY-MM-DD`, `time` = `HH:MM` (local, APP_TIMEZONE).
- **Errors** always:
  ```json
  {"error": {"code": "EMAIL_TAKEN", "message": "This email is already registered", "details": null}}
  ```
- **Demo account** (ACC-08): every non-GET request → `403 DEMO_READ_ONLY`, except chat (including
  the plan preview a chat answer creates for its card), exam attempts, the shop
  (`POST /progress/shop/buy`, `PUT /progress/wallet/equipped`) and marking notifications read
  (`POST /notifications/{id}/read`, `POST /notifications/read-all`).

## Error codes

| Code | HTTP | When |
|---|---|---|
| VALIDATION_ERROR | 422 | Body/query fails schema validation (`details` = list of `{field, msg}`) |
| UNAUTHORIZED | 401 | No/expired session |
| INVALID_CREDENTIALS | 401 | Wrong email or password (one generic message, ACC-02) |
| WRONG_PASSWORD | 400 | Wrong current password when changing the email (ACC-07); never 401, which means signed out |
| ACCOUNT_LOCKED | 423 | 5 failed sign-ins, locked 5 min |
| EMAIL_TAKEN | 409 | Sign-up with existing email |
| NOT_FOUND | 404 | Missing or not yours |
| CSRF_REJECTED | 403 | A POST/PUT/PATCH/DELETE whose `Origin` (else `Referer`) is neither `FRONTEND_ORIGIN` nor the API's own host, or that a browser marks `Sec-Fetch-Site: cross-site`; in production also one that carries the session cookie but no `Origin`/`Referer` (ACC-02, R7) |
| AI_KEY_INVALID | 400 | The student's own AI key was refused or its test call failed (`message` = the service's short reason; IDEA-005) |
| AI_KEY_MODEL_UNKNOWN | 400 | The chosen model is not in the key's model list (IDEA-005) |
| AI_KEY_NO_MODEL | 400 | The key's model list has no chat model (IDEA-005) |
| AI_KEY_SECRET_NOT_SET | 409 | The server still uses the default `SECRET_KEY`, so a key is not stored (it could not be kept secret); not raised when `APP_ENV=test` (IDEA-005, R7) |
| NO_COURSE | 409 | Planning/task creation with no course (ACC-06) |
| COURSE_CODE_TAKEN | 409 | Adding a course, renaming its code or unarchiving it while another active course has the same code, ignoring case and spaces (SET-01); `details.course_id` = the other course |
| COURSE_UNSORTED | 409 | DELETE /courses/{id} on the Unsorted course: it holds the Books of deleted courses and cannot be deleted (SET-01) |
| SLOT_CONFLICT | 409 | Weekly free slot overlaps a class slot (SCH-03) |
| INVALID_TOKEN | 400 | Password reset link unknown, used or expired (ACC-05) |
| PLAN_REPLACED | 409 | "Add to schedule" on a chat draft that a newer plan, or an automatic replan, replaced (only the newest draft is kept) (SCH-04, BUG-22, R44) |
| MOVE_REJECTED | 409 | Session drag breaks a rule (`details.reason`) (SCH-09); also a new busy or class slot over a session of today, or a locked one, that cannot be pushed to a later free time that day (SCH-03) |
| SESSION_CONFLICT | 409 | A study session added by hand breaks the same rules as a drag (`details.reason`) (SCH-01) |
| TASK_DONE | 400 | Adding a study session to a task that is already done (SCH-01) |
| FILE_TYPE_NOT_ALLOWED | 415 | Not pdf/docx/pptx/odp/txt/md, a code file (py, js, ts, jsx, tsx, java, c, h, cpp, hpp, cs, go, rs, kt, php, rb, sql, sh) or png/jpg/jpeg/webp; an image whose signature is not a real image; a txt/md/code file that looks binary (NUL byte, or neither UTF-8 nor cp1258 text) (LIB-01, LIB-14) |
| UNSUPPORTED_FILE | 415 | An answer photo that is not a real PNG/JPG/WEBP image (EXM-25) |
| FILE_TOO_LARGE | 413 | > 20 MB (answer photos: > 8 MB) |
| QUOTA_EXCEEDED | 413 | User storage full (LIB-09) |
| FILE_NOT_READY | 409 | File still processing / failed |
| FILE_NOT_FAILED | 409 | Retry asked for a file that is not `failed` (ready or still processing) (LIB-02) |
| NOT_ENOUGH_CONTENT | 422 | Sources too short for N questions (EXM-01) |
| ASSET_LOCKED | 409 | Live co-editing: a classmate holds the asset's soft lock (`details.by`); try again after they release it (v2 WP18) |
| ALREADY_MEMBER | 409 | Sharing: that classmate is already in the Book, or it is the owner (v2 WP17) |
| NO_EDITOR | 409 | Sharing: the owner leaves a Book that has no editor to take it over (v2 WP17) |
| QUIZ_NOT_READY | 409 | Quiz game: the next session is still preparing or its 30 s bar is not full (`details.seconds`), or the session is not running (v2 WP15) |
| ALREADY_ANSWERED | 409 | Quiz game: that question of the session was answered already (v2 WP15) |
| EXAM_EMPTY | 409 | Publishing an exam with 0 questions (EXM-04) |
| ATTEMPT_SUBMITTED | 409 | Changing a submitted attempt (also when a timed attempt ran out) |
| ATTEMPT_NOT_SUBMITTED | 409 | Result or retry requested before submit |
| QUESTION_HIDDEN | 409 | Editing, reporting, re-checking or opening the source of a question whose answer the student has not seen yet (EXM-16) |
| ANSWER_LOCKED | 409 | Changing an answer that practice already checked (EXM-16) |
| NO_FEEDBACK | 409 | `check` on a real-exam attempt: answers show after submit (EXM-18) |
| NOT_VERIFIED | 409 | Real exam on an exam with no verified question (EXM-18) |
| ANSWER_NOT_SUPPORTED | 409 | A fix whose answer is not found in the source passage; send it again with `force=true` (EXM-17) |
| NO_SOURCE | 409 | AI re-check of a question whose source passage is gone (EXM-17) |
| NO_WEAK_TOPICS | 409 | Weak-topic exam with no weak topic in the answer history (EXM-20) |
| NO_HINTS | 409 | A 50/50 hint asked in a real exam (PRG-07) |
| RATE_LIMITED | 429 | Too many guest sign-ups from one address (`GUEST_PER_HOUR`) or chat messages per minute (`CHAT_PER_MINUTE`), or AI key saves / tests / model switches per user per hour (`AI_KEY_CHECKS_PER_HOUR`); `details.retry_after_s` |
| LLM_UNAVAILABLE | 503 | AI timeout/quota/network after retry (UI shows fallback message) |
| LLM_BAD_OUTPUT | 502 | AI output invalid after retry |
| AI_UNAVAILABLE | 503 | Reading an answer photo failed because the AI is off or failed; the student types the answer (EXM-25). Also "explain this spot" in a lecture without AI (v2 WP14) |
| INTERNAL_ERROR | – | Only as the `code` of an `error` event on `POST /chat/stream`, when the server failed after the stream had started (the HTTP status was already 200; CHT-01, ADR 0014) |
| NOT_IMPLEMENTED | 501 | Stub endpoint |
| BAD_REQUEST | 400 | A request the framework rejects before any endpoint runs (e.g. a body that is not JSON) |
| NOT_ALLOWED | 405 | The path exists but not with this HTTP method |
| HTTP_ERROR | – | Any other framework HTTP error; the response keeps that error's own status |

## Auth & account (owner: lead)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /auth/signup *public* | UserCreate → UserPublic 201 + cookie | ACC-01 | ✅ |
| POST | /auth/signin *public* | LoginRequest → UserPublic + cookie | ACC-02, ACC-04 | ✅ |
| POST | /auth/signout | – → 204, cookie cleared | ACC-03 | ✅ |
| GET | /auth/me | – → UserPublic (v2: + `ai_enabled`) | ACC-02 | ✅ |
| PATCH | /auth/me | UserUpdate → UserPublic. `name`, `language`, `theme`, `onboarding_done`, `save_chat_history` may be left out but not sent as `null` (`422 VALIDATION_ERROR`). `learner_level` (primary / middle / high / university) sent here is the student's own choice: the server sets `learner_level_source` to `student`, so a later inferred guess never overwrites it; `null` clears both. **v2:** `ai_enabled: false` is the No-AI switch (ADR 0020, D10): every AI call of that student's requests is refused and each feature uses its algorithm path; `null` → `422` | ACC-07, SET-03, ACC-12, v2 WP02 | ✅ |
| POST | /auth/password/forgot *public* | PasswordForgot → 202 (always the same answer; link written to the server log, no mail server in the MVP) | ACC-05 | ✅ |
| POST | /auth/password/reset *public* | PasswordReset → 204 (single use, 30 min; signs out every session) | ACC-05 | ✅ |
| POST | /auth/email | EmailChange → UserPublic (needs the password) | ACC-07 | ✅ |
| GET | /account/export | → application/zip (data.json + original files) | ACC-10 | ✅ |
| POST | /account/delete | AccountDelete `{"confirm": "DELETE"}` → 204, cookie cleared; removes files, chunks, index rows, logs | ACC-10 | ✅ |
| GET / PATCH | /settings/study-preferences | – / StudyPreferencesUpdate → StudyPreferences. Fields other than `preferred_start`/`preferred_end` sent as `null` → `422 VALIDATION_ERROR`; a study window with `preferred_end` at or before `preferred_start` → `422 VALIDATION_ERROR` (a single end is checked against the stored start, and the reverse). `refused_rules` (list of `PlanRule`, v2.10): rules the planner may not break for a deadline (A05 R36); the plan follows at once. `aquarium_scene` (lively / calm / off, default lively) is stored per account; `chat_backdrop` (bool, default `true`, v1.18) switches the aquarium scene behind the chat on or off, PATCH refuses `null` | SET-02, SET-07 | ✅ |
| GET | /settings/ai-key | → AiKeyPublic or `null` (never the key; `key_hint` = last 4 characters) | IDEA-005 | ✅ |
| PUT | /settings/ai-key | AiKeyCreate → AiKeyPublic. Reads the key's model list, picks `model` or the strongest one (`ai.model_rank`), makes one test call, then stores the key encrypted; a failing key is not stored (`AI_KEY_INVALID`, `AI_KEY_MODEL_UNKNOWN`, `AI_KEY_NO_MODEL`); refused while `SECRET_KEY` is the default (`AI_KEY_SECRET_NOT_SET`). PUT, PATCH and POST …/test count towards `AI_KEY_CHECKS_PER_HOUR` (`RATE_LIMITED`) | IDEA-005 | ✅ |
| PATCH | /settings/ai-key | AiKeyUpdate → AiKeyPublic (another model of the saved key, tested first) | IDEA-005 | ✅ |
| POST | /settings/ai-key/test | → AiKeyPublic with `status` ok / failed and the reason | IDEA-005 | ✅ |
| DELETE | /settings/ai-key | → 204 | IDEA-005 | ✅ |
| GET | /settings/ai-usage | → AiUsage {today, last_7_days, today_by_feature, last_7_days_by_feature}: requests and tokens per AI service (`own:<provider>` for the student's own key), chat and other features together, most tokens first, with the known free tokens-per-minute limit; and per feature (chat, exam, library, planner, v1.13). Days are local (`APP_TIMEZONE`). Requests answered by the offline stub are not shown | SET-05 | ✅ |
| GET / PATCH | /settings/notification-preferences | – / NotificationPreferencesUpdate → NotificationPreferences | SET-04 | ✅ |

**Session and cookie rules (R7).** Every sign-in, sign-up, guest and demo start issues a new token and deletes the token the browser presented (no session fixation). Sign-out, password reset and account delete remove the server-side rows. A session without "remember me" ends after `SESSION_IDLE_HOURS` idle or `SESSION_MAX_HOURS` in all; "remember me" and guest sessions last `REMEMBER_ME_DAYS` and do not slide. The cookie is `HttpOnly; Path=/; SameSite=<COOKIE_SAMESITE, default lax>` and `Secure` when the request is HTTPS (`X-Forwarded-Proto`), when `APP_ENV=prod`, or when `COOKIE_SAMESITE=none`. Sign-in, sign-up, guest and reset requests are limited to `AUTH_PER_MINUTE` per IP address (`RATE_LIMITED` 429). Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: same-origin`, a `Content-Security-Policy` (API answers: `default-src 'none'; frame-ancestors 'self'`) and, over HTTPS or in production, `Strict-Transport-Security`.

## Courses (owner: member 5)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /courses?include_archived=false | → list[Course] | SET-01 | ✅ |
| POST | /courses | CourseCreate → Course 201 (`COURSE_CODE_TAKEN` if an active course has this code) | SET-01, ACC-06 | ✅ |
| PATCH | /courses/{id} | CourseUpdate → Course (`COURSE_CODE_TAKEN` when a new code or unarchiving clashes with an active course; `code`, `name`, `credits`, `color`, `archived` sent as `null` → `422 VALIDATION_ERROR`) | SET-01 | ✅ |
| DELETE | /courses/{id} | → 204. Its Books and lectures move to the Unsorted course; its tasks (with their planned sessions) and class slots are deleted; the plan is fitted again (`COURSE_UNSORTED` 409 for the Unsorted course) | SET-01 | ✅ |

v2: `Course.unsorted` marks the student's "Unsorted" Course (code `UNS`), created the first time a
Book is made without a Course. It works like any other Course.

## Books (v2, ADR 0020; owner: Khôi)

Spec: `docs/v2/02 Core objects/Book.md`. Only the owner reaches a Book for now (sharing: WP17);
another student's Book, a missing one and one in the trash all answer `404 NOT_FOUND`.

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /books | BookCreate → Book 201. No `course_id` → the Unsorted Course; another student's `course_id` → `404 NOT_FOUND`; a deadline without timezone → `422 VALIDATION_ERROR` | BOOK (WP03) | ✅ |
| POST | /books/upload | multipart `file`, `mode` = `new_book` (default; optional `course_id`) / `into_book` (+ `book_id`) / `merge_asset` (+ `asset_id`) → BookUpload 201 `{book, file, assets, confidence}`. Types: pdf, docx, pptx, odt, odp, xlsx, csv, ipynb, txt, md, code, png/jpg/webp, mp4/webm (else `415 FILE_TYPE_NOT_ALLOWED`). The file is cut into assets (A13) while the request waits; the original stays as a StoredFile of the Book, its pictures become Image assets. `merge_asset` adds a section to a Text box or items to a quiz / flash cards / links as a new version; another format or nothing that fits → `422`. Unreadable, empty or protected file → `422 VALIDATION_ERROR`; `413 FILE_TOO_LARGE` / `QUOTA_EXCEEDED`; a refused file saves nothing | BOOK (WP05) | ✅ |
| POST | /books/from-course | CourseBookCreate (`title`, `markdown` of the chat's `course_save` card, optional `course_id`) → BookUpload 201 (`file` null): one Text asset per `##` chapter, the source list as a Links asset; no text → `422` | BOOK, CHT-16 (WP05) | ✅ |
| GET | /books?course_id=&status=&trash=false&include_archived=false&sort=deadline | → list[Book]. `trash=true` lists the trash instead; Books of archived Courses only with `include_archived=true`; `sort` = `deadline` (none last) / `created` (newest first) / `name`. A Book whose deadline passed while not done becomes `late` on read | BOOK (WP03) | ✅ |
| GET | /books/cards?course_id=&sort=deadline | → list[BookCard] (Dashboard, Course Books tab): Course, assets count and % studied, minutes left (A01), the student's own stars, linked tasks, scheduled, members | BOOK (WP03) | ✅ |
| GET | /books/{id} | → Book | BOOK (WP03) | ✅ |
| GET | /books/{id}/card | → BookCard | BOOK (WP03) | ✅ |
| GET | /books/{id}/members | → list[BookMember]: the owner first (`id` 0, from the Book), then the members, oldest first | Sharing (v2 WP17) | ✅ |
| POST | /books/{id}/members | BookMemberCreate (`email`, `role` editor / viewer) → BookMember 201; owner only (others `404`); unknown email `404`; already in it or the owner `409 ALREADY_MEMBER`; the classmate gets a notification | Sharing (v2 WP17) | ✅ |
| PATCH | /books/{id}/members/{user_id} | BookMemberUpdate (`role`) → BookMember; owner only | Sharing (v2 WP17) | ✅ |
| DELETE | /books/{id}/members/{user_id} | → 204: the owner removes a member, or a member leaves. The owner "removing" themself leaves: the Book passes to the longest-standing editor (into their Unsorted Course); without an editor `409 NO_EDITOR`. Deleting the account does the same hand-over first | Sharing (v2 WP17) | ✅ |
| PUT | /books/{id}/my-schedule | MemberSchedule (`schedule`) → BookMember: each member chooses whether to plan the Book for themself (the owner's choice is the Book's `schedule`); the plan follows | Sharing (v2 WP17) | ✅ |
| POST | /books/{id}/organize | → OrganizeResult: the Organize button (A02). Suggested arrows are added at once (`by` = algorithm, `confidence` = similarity; at most 3 per asset; prerequisite when a term defined in one asset is used in the other, labels "example of" / "part of"), groups (`board.clusters`) and positions for every asset (`layout` layered when the arrows are mostly one way, else force-directed; `overlaps`, `crossings`, `confidence`). The student's own arrows are never removed; earlier suggested arrows are replaced; no asset content changes | A02 (v2 WP13) | ✅ |
| POST | /books/{id}/organize/undo | → BoardState: the board and the suggested arrows before the last Organize come back exactly; arrows the student drew since stay; nothing to undo → `404` | A02 (v2 WP13) | ✅ |
| GET | /books/{id}/graph | → BookGraph: every asset with `position`, `cluster_id`, `key_terms`, `difficulty`, and every arrow, for the graph view | A02 (v2 WP13) | ✅ |
| PATCH | /books/{id} | BookUpdate → Book. `course_id: null` moves the Book to the Unsorted Course; a later deadline reopens a late Book; done and late Books stay editable; `name`, `schedule`, `protected_default`, `auto_lecture_schedule` sent as `null` → `422` | BOOK (WP03) | ✅ |
| DELETE | /books/{id} | → 204: moves the Book to the trash; after 30 days a lazy job deletes it and its assets for good (stars stay) | BOOK (WP03) | ✅ |
| POST | /books/{id}/restore | → Book: out of the trash (idempotent) | BOOK (WP03) | ✅ |
| POST | /books/{id}/done | → Book: the done button; the flag totals the owner's stars into `stars_total` | BOOK (WP03) | ✅ |

**Roles (v2 WP17):** a shared Book is seen by its members everywhere the owner sees it (`GET /books`, assets, asset search, the Quiz game pool, lectures); **viewers** read and study, **editors** also edit content, the **owner** also invites, changes roles, trashes and restores. Anyone else still gets `404`. Each member has their own stars, progress, weak points and schedule choice; stars for creating an asset go to its creator; AI runs on the asking member's own quota or key. A lecture with `scope` shared is visible to all members of its Books.

## Live co-editing (v2 WP18; owner: Khôi)

`WS /api/v1/books/{id}/live`, signed in by the session cookie; a non-member is closed with code 4404 (like "no such Book"). Viewers receive; the owner and editors also send. Messages are JSON objects with a `type`; state is kept in memory by the server process (no background workers, ADR 0005).

| Direction | `type` | Fields | Meaning |
|---|---|---|---|
| server → client | `hello` | `user_id`, `role`, `locks` (asset → user) | sent once on join |
| client → server | `lock` / `heartbeat` / `unlock` | `asset_id` | step 1, soft lock: one member edits an asset at a time; a lock without a heartbeat ends after 30 s; `lock_refused` (`by`) when someone else holds it. While it is held, another member's `PATCH /assets/{id}` of title or content → `409 ASSET_LOCKED`. Unlock (or leaving) saves a merged text |
| server → client | `locked` / `unlocked` | `asset_id`, `by` | to every member |
| server → client | `asset_added` / `asset_changed` (`version`) / `asset_trashed` | `asset_id`, `by` | pushed at once after any saved change of the Book, also through the REST routes |
| client → server | `crdt_sync` | `asset_id` | step 2 (Text boxes only): the whole document as one base64 Yjs update → `crdt_state` |
| client → server | `crdt_update` | `asset_id`, `update` (base64 Yjs update) | merged on the server with pycrdt and sent to every member as `crdt_update` (`by`); several members may type at once |
| client → server | `crdt_save` | `asset_id` | saves the merged text as a new asset version (also after every 20 updates and on unlock): measured, stars only to the creator → `saved` (`version`) |
| server → client | `error` | `code`, `message` | e.g. a viewer sending, an asset of another Book (`NOT_FOUND`), a broken update (`VALIDATION_ERROR`) |

## Assets (v2, ADR 0020; owner: Khôi)

Spec: `docs/v2/02 Core objects/Asset.md`. An asset is reached through its Book: an asset of a Book
the student cannot reach, a missing one and one in the trash all answer `404 NOT_FOUND`. Every
change of title or content saves a version (kept 30 days, the latest always kept).

`Asset.measure` (WP06) is filled when an asset is made and again after every content change, not
on a rename: length, difficulty, complexity, `completion_minutes`, levels 1–5, `confidence` (A01),
the levels blended with `user_rating` (A10; a new rating blends at once) and `effort_factor` with
`effort_notes` (A21). The editor may send `editing_seconds` with a create or an update.

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /books/{id}/assets?trash=false | → list[Asset], oldest first; `trash=true` lists the Book's trashed assets | AST (WP04) | ✅ |
| POST | /books/{id}/assets | AssetCreate → Asset 201. `content.format` = text / quiz / comparison / flashcard / image / video / links; invalid content (1 comparison panel, a video with no file or link, unknown format) → `422`; `protected` left out → the Book's `protected_default` | AST (WP04) | ✅ |
| POST | /books/{id}/assets/link | LinkAssetCreate → Asset 201: a Links asset (`created_by` web_link); only `http(s)` URLs | AST (WP04) | ✅ |
| POST | /books/{id}/assets/import-csv | CsvImport → Asset 201: Anki / Quizlet export (term and definition per line; tab, `;` or `,`) → one flash-card asset; no pairs or more than 2000 → `422 VALIDATION_ERROR` | AST (WP04) | ✅ |
| GET | /assets/{id} | → Asset | AST (WP04) | ✅ |
| PATCH | /assets/{id} | AssetUpdate → Asset; a new title or content = new version; another format → `422 VALIDATION_ERROR`; `title`, `protected`, `schedule`, `done` sent as `null` → `422` | AST (WP04) | ✅ |
| DELETE | /assets/{id} | → 204: to the trash (stars stay) | AST (WP04) | ✅ |
| POST | /assets/{id}/restore | → Asset (idempotent) | AST (WP04) | ✅ |
| GET | /assets/search?q=&book_id=&asset_id=&course_id=&limit=6 | → list[SearchHit]: passages of the student's own assets (paragraph, quiz item, card …), keyword search re-ranked by MMR (λ 0.7) so they cover different ideas; `asset_id`, `book_id`, `file_name` = asset title, `file_id` + `page` = the original file page when the asset came from a file. Trash never found. Passages are indexed on every save (and for older assets by the lazy job `a19_index`). Chat questions about the student's material also search these passages | A19 (v2 WP13) | ✅ |
| POST | /assets/{id}/read | → Asset: read a picture asset now (A03): local OCR (PaddleOCR finds the lines, VietOCR reads them; RapidOCR when they are not installed; OpenCV boxes and arrows → `diagram_lines` "A → B", tables → Markdown rows). The give-up rule hands it to AI only when OCR is unsure (low confidence, few real words, a chart or photo, unlinked arrows); AI wins only with more real words and the same numbers (referee). Saves `ocr_text`, `diagram_lines`, `image_type`, `read_by` (ocr / ai), `read_confidence`, `unreadable` as a new version. Not a picture → `422`. New pictures are also read on their own by the lazy job `a03_read_images` | A03 (v2 WP19) | ✅ |
| GET | /assets/{id}/related | → list[RelatedAsset]: the 5 assets most like this one in its Book (TF-IDF + shared key terms + same section) | A02 (v2 WP13) | ✅ |
| GET | /assets/{id}/versions | → list[AssetVersion], newest first | AST (WP04) | ✅ |
| POST | /assets/{id}/versions/{version}/restore | → Asset: the old title and content come back as a new version; unknown version → `404` | AST (WP04) | ✅ |
| POST | /assets/{id}/copy | AssetCopy → Asset 201: a copy in another Book the student may edit | AST (WP04) | ✅ |
| POST | /assets/{id}/grade | ComparisonGradeRequest → ComparisonGrade: each panel of a comparison graded against its `reference_panel` (rules; an unsure panel goes to the AI referee); logged as one answer, the same text only once. No reference panel, an empty one or another format → `422 VALIDATION_ERROR` | A16 (WP07) | ✅ |
| POST | /assets/{id}/ai-notes/{note_id}/accept | → Asset: the AI-column note moves into a Text box's content as a new version (`changed_by` ai); other formats → `422 VALIDATION_ERROR`; unknown note → `404` | AST (WP04) | ✅ |
| GET | /books/{id}/links | → list[AssetLink] (arrows to trashed assets left out) | AST (WP04) | ✅ |
| POST | /books/{id}/links | AssetLinkCreate → AssetLink 201: both assets in that Book else `404`; the same two assets and kind again updates the label | AST (WP04) | ✅ |
| DELETE | /links/{id} | → 204 | AST (WP04) | ✅ |
| POST | /sessions/{id}/note | SessionNoteCreate → Asset 201: the "Session note" button after a mission makes a Text box (time + note) in the mission's Book or its task's linked Book; neither → `422 VALIDATION_ERROR` | AST (WP04) | ✅ |

## Lectures (v2 WP14, A12; owner: Khôi)

A lecture teaches one or several Books of one Course from the basics to the hard parts: Lecture → units → lessons. The old chat lesson mode stays until WP20.

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /lectures | LectureCreate (`book_ids` 1–10 of one Course, else `422`; `title`, `scope`) → LectureView 201. Requires AI (`503 AI_UNAVAILABLE` when AI is off or fails). Pre-orders assets by prerequisite arrows, reuses definitions from other Books of the Course if present, then calls AI (`lecture_outline.md`) to build Units (with `summary`) and Lessons (with `title`, `objective`, `asset_ids`, `estimated_minutes`, `missing_concepts`); deterministic validation drops invented/duplicate IDs and keeps every substantive asset | A12 (v2.20) | ✅ |
| GET | /lectures?book_id= | → list[Lecture], newest first; `book_id` = lectures that use that Book; flags `outdated: true` if source Books changed since `built_at` | A12 | ✅ |
| GET | /lectures/{id} | → LectureView: `units` (each with `summary`, `lessons`, `done` when all lessons are done, `needs_practice` without a quiz or flash card), `gaps` (`missing_concepts` from AI), `lecture.outdated` & `lecture.changes` ("new: …", "changed: …", "removed: …"); another student's → `404` | A12 | ✅ |
| PATCH | /lectures/{id} | LectureUpdate (`title`, `schedule`) → LectureView; the switch replans (R21c) | A12, R21c | ✅ |
| DELETE | /lectures/{id} | → 204; its assets stay in their Books | A12 | ✅ |
| POST | /lectures/{id}/rebuild | → LectureView: rebuild the AI outline after source Books changed (single Update button; requires AI → `503 AI_UNAVAILABLE` when off). Clears `outdated` and `changes`; untouched lessons keep `status`, `content_markdown` and `ai_notes`, while changed lessons reset to `todo` / `changed: true`. Background job `lecture.rebuild` only flags `outdated: true` without calling AI | A12 (v2.20) | ✅ |
| PATCH | /lessons/{id} | LessonUpdate (`status` done / todo) → LectureLesson; stars for the lesson and, when all lessons of the unit are done, for the unit (A15) | A12, A15 | ✅ |
| POST | /lessons/{id}/generate | Optional LessonGenerateRequest (`force`, default false) → LectureLesson: lazily authors and caches AI Markdown study content (`content_markdown`, `generated_at`) grounded in the lesson's source assets (`lecture_lesson.md`). Returns cached content when already generated and unchanged unless `force: true`. AI off or failing → `503 AI_UNAVAILABLE` | A12 (v2.20) | ✅ |
| POST | /lessons/{id}/explain | LessonExplainRequest (`selection`, `question`) → LectureLesson: highlight any text in the lesson's AI-written content (Markdown-tolerant matching) to ask AI for an explanation saved in `lesson.ai_notes`. Selection not in lesson → `422`; AI off or failing → `503 AI_UNAVAILABLE` | A12 (v2.20) | ✅ |
| DELETE | /lessons/{id}/notes/{note_id} | → LectureLesson: remove one saved highlight explanation note from `lesson.ai_notes` | A12 (v2.20) | ✅ |
| POST | /units/{id}/quiz | → Exam 201: 5 questions from the unit's assets (A07, more on weak assets), taken like any exam (A16 grading, A15 stars, A08 weak points); never blocks the unit; `NOT_ENOUGH_CONTENT` 422 when the unit is too short | A12 unit quiz | ✅ |
| POST | /lectures/{id}/cram | → Exam 201: 10 questions before the Course's next exam: the lecture's weak assets first, then the assets the exam task links to, then the rest | A12 cram drill | ✅ |
| POST | /lectures/guided-hint | GuidedHintRequest (`question_id`, `step` 1–3) → GuidedHint: 1 a hint, 2 a partial step, 3 the full solution (`final`). AI writes steps 1–2 when on (`by_ai`); a hint that gives the answer away is replaced by the rule hint. A question of another student → `404` | A12 guided solving | ✅ |
| POST | /lectures/explain | ExplainRequest (`asset_id`, `selection` from the asset's text, `question`) → Asset with a new AI-column note (`highlight` = the spot); the content never changes. Selection not in the asset → `422`; AI off or failing → `503 AI_UNAVAILABLE` | A12 step 8 | ✅ |

A lecture with `schedule` on, whose Books include one chosen for scheduling (and `auto_lecture_schedule` on), replaces those Books' work in the plan by one piece of work in lecture order (missions of kind `lesson`), without the lessons already done (seam S5).

## Quiz game "Luyện liên tục" (v2 WP15, A14; owner: Khôi)

Questions until the student leaves, in sessions of up to 15. No lives, no penalty; the per-question timer is off by default.

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /quiz/ready | Query `mode`, `book_id`, `lecture_id` → `{"ready": bool, "count": int, "generating": bool}`: checks cached AI questions without calling AI (`generating` is true while background pre-generation after `POST /lectures` is still running) | A14 | ✅ |
| POST | /quiz | QuizStart (`mode` one_book + `book_id` / all_books / survival, optional `lecture_id`, `timer`, `refresh`) → QuizSessionView 201: session 1 runs at once, session 2 is prepared meanwhile (`next_session_id`). AI authors conceptual `multiple_choice` and `true_false` questions only (no `fill_blank`, `by_ai=true`, `quiz_game.md`) from the chosen Books or Lecture's AI lessons & assets; legacy rule-based bank rows are ignored. Picked by A14: weak topics, due FSRS cards, 75 % expected success, unseen, not the last 10. No assets → `422 NOT_ENOUGH_CONTENT`; AI off or failing → `503 AI_UNAVAILABLE` | A14 (v2.21) | ✅ |
| GET | /quiz/sessions/{id} | → QuizSessionView: the next question (`QuizQuestion`, no answer), or for a prepared session `ready_at` (30 s after the session before ended; null while it runs) | A14 | ✅ |
| POST | /quiz/sessions/{id}/answer | QuizAnswer (`question_id`, `answer`, `certainty`, `time_ms`) → QuizFeedback (right / wrong, `correct_answer`, `explanation`, progress, `finished`). Graded by rules (A16), recorded through seam S7 (mastery, luck checks, stars, Daily counts), FSRS card updated (wrong → due again in 10 min). Survival: the third wrong answer ends the session. Not in the session → `404`; twice → `409 ALREADY_ANSWERED`; session not running → `409 QUIZ_NOT_READY` | A14, A16 | ✅ |
| POST | /quiz/sessions/{id}/leave | → QuizSummary (the card after a session: `score` %, results per Course, `next_session_id`). The minutes count as study time (`quiz_game`, gaps over 10 min cut) | A14, A22 | ✅ |
| POST | /quiz/sessions/{id}/start | → QuizSessionView: start the prepared session. Before the bar is full → `409 QUIZ_NOT_READY` with `details.seconds` | A14 | ✅ |
| GET | /quiz/records?course_id= | → list[QuizRecord]: one per finished session and Course, newest first; in all-Books mode every answer counts for its own Course | Quiz game | ✅ |

Cards due by tomorrow in Books (or assets) chosen for scheduling come back as one short review mission per Book (15–30 min, kind `review`) even when the game is not opened.

## Butler (v2 WP16, A20; owner: Khôi)

The global chat box. Commands become a plan of catalogue actions (`task.add`, `task.edit`, `session.move`, `session.skip`, `rest_day.add`, `book.create`, `lecture.start`), each dry-run with the page's own checks; nothing changes before the student answers in their own words. There is no action that deletes a Book or an asset or touches the account or the AI key. Without AI (No-AI mode, AI switched off, no key or quota) the butler is off; every page still works by hand (D10).

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /butler | ButlerMessage (`text`, `conversation_id` = continue an old chat or null = new, `page` e.g. "book:12") → ButlerReply. `kind`: **plan** (the steps; `actions` with status planned), **running** (the reply was a yes: actions confirmed), **cancelled** (a no), a new **plan** (a change: "ok but …", read by AI; the old plan is stopped), **answer** (a question: the chat's answer in `response`, Books first with citations), **clarify** (nothing could be done, says why), **off** (no AI). Clear yes / no are read by rules ("ok", "đồng ý", "không", "thôi"), the rest by AI. Several jobs in one line ("…; …", "rồi", "then") make one plan. Rate-limited like the chat | A20 (v2 WP16) | ✅ |
| POST | /butler/plans/{plan_id}/step | → ButlerReply: runs the next confirmed action through the page's own function (live editing); call again until `kind` is done. A failing action is `failed` with `result.error`, the rest goes on | A20 step 6 | ✅ |
| POST | /butler/plans/{plan_id}/stop | → ButlerReply: what has not run yet is `stopped` | A20 step 7 | ✅ |
| POST | /butler/plans/{plan_id}/undo | → ButlerReply: stops, then undoes the applied actions last first (`undone`); Undo may remove only what the butler created (its Book goes to the trash, its tasks and lectures are deleted); possible while the chat exists | A20 step 7 | ✅ |
| GET | /butler/actions?conversation_id= | → list[ButlerAction]: the visible action history, newest first; another student's plan → `404` on every plan route | A20 | ✅ |
| GET | /butler/suggestions | → list[ButlerSuggestion] (`kind` missions_left after 18:00 with 2+ missions left / deadline_risk / weak_before_exam within 7 days / book_untouched for 7 days), in the student's language | Chat module | ✅ |

**Graded work (v2, ADR 0020):** the chat and the butler do graded work and answer-key searches; the answer ends with a "learn it too" nudge (`checks_passed` has `learn_nudge`), the closest asset gets `needs_review`, and a `graded_work` safety event keeps the evidence (only the rule in a private chat). Only cheating while an exam or quiz is running is still declined.

## Schedule & dashboard (owner: member 2)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /free-slots | → list[FreeSlot] | SCH-03 | ✅ |
| PUT | /free-slots/weekly | list[FreeSlotCreate] (weekday set) → list[FreeSlot]; replaces all weekly slots (grid paint); new busy/class time pushes planned sessions later that day, then the plan follows from tomorrow (R44). 409 `MOVE_REJECTED`, nothing saved, only when a session of today or a locked one finds no room | SCH-03, ACC-06 | ✅ |
| POST | /free-slots | FreeSlotCreate → FreeSlot 201 (one-off exception); a busy/class slot pushes planned sessions later that day, then the plan follows from tomorrow; 409 `MOVE_REJECTED` as above | SCH-03 | ✅ |
| PATCH | /free-slots/{id} | FreeSlotUpdate → FreeSlot (update course_id / label on class or busy slot) | SCH-03 | ✅ |
| DELETE | /free-slots/{id} | → 204 | SCH-03 | ✅ |
| POST | /timetable | TimetableImport (`rows` of TimetableRow **or** `csv` text `weekday,start,end,course,room`; weekday 0–6 = Mon–Sun or a name: Mon, Thứ 2, T2; a header line is skipped) → TimetableImportResult 201: the class slots created (room → `label`), `created_courses`, `reused_courses` (an active Course with the same code or name, case and spaces ignored; archived ones are never used), `skipped` (rows already in the grid). Free time under a class is cut out. A bad row or two rows that overlap → `422 VALIDATION_ERROR` with `details.row` (CSV line number, header included; form rows from 1), nothing saved; a locked mission (or one today) that a class would cover → `409 MOVE_REJECTED`, nothing saved | D18 (v2 WP12) | ✅ |
| GET | /lesson-hours?start=YYYY-MM-DD&end=YYYY-MM-DD | → list[LessonHour]: open exams that take place on a class of their Course, to draw on that class; `exact` = false when the deadline named no hour. Move one with `PATCH /tasks/{id}` `deadline`, take it off with `on_lesson_hour: false` | A05 R28–R30 (WP11) | ✅ |
| GET | /tasks?status=&course_id= | → list[Task] | SCH-02 | ✅ |
| POST | /tasks | TaskCreate → Task 201. A06 reads title + `description`: `book_id`, `asset_ids` (assets it names, e.g. "chương 3"), `link_status` auto / unlinked, `link_confidence`; with `est_hours` empty the hours come from the text, else the linked assets' minutes, else the type's default. A `book_id` sent by the student → `link_status` user (never changed by A06). Unlinked tasks are tried again when a Book or asset of the Course changes and every 6 h (lazy job `a06_retry`, which also asks AI about one unsure task through the referee). With no plan yet, the next request makes the first plan (D21, lazy job `planner.first_plan`) | SCH-02, DSH-05, A06 (v2 WP12) | ✅ |
| POST | /tasks/parse | QuickAdd → ActionCard task_confirm (`payload.tasks`, `warnings`, `question`); saves nothing | DSH-05 | ✅ |
| PATCH | /tasks/{id} | TaskUpdate → Task (a `deadline` without a time zone → `422 VALIDATION_ERROR`). `book_id` / `asset_ids` = a link by hand (`link_status` user; assets bring their Book, assets of two Books → 422, another student's → 404); `unlink: true` removes the link and keeps it removed; a new title or description lets A06 look again at its own link. The planner plans only the linked assets of a chosen Book for the task | SCH-08, A06 (v2 WP12) | ✅ |
| DELETE | /tasks/{id} | → 204 (also deletes its future sessions) | SCH-08 | ✅ |
| POST | /plans/generate | – → StudyPlan: plans from now on and **saves** it (accepted=true, version+1), no preview (R44). Plans open tasks and the Books / assets with `schedule` on. `shortfalls` by task, `book_shortfalls` by Book, `confidence` 0–1, `changes` = what moved since the plan before. `rules_broken` = rules broken for a deadline, with the work and the days; `risks` = every deadline with `coefficient`, `state` (safe / tight / rules_broken / impossible), `missing_minutes` and 25 / 50 / 75 % `targets`; `load` = this week's load (0.85 / 1 / 1.1) | SCH-04, SCH-05, SCH-07, A05 (WP10) | ✅ |
| POST | /plans/study-today | – → StudyPlan: the "Study today" button. Opens today when it is a rest day, pulls missions from the next days into today and plans the other days again; makes the first plan when there is none | A05 R7 (WP10) | ✅ |
| GET | /plans/current | → StudyPlan in use, or 404. `changes` + `changed_at`: what the last automatic replan moved and when | SCH-01, A05 R44 | ✅ |
| GET | /plans/priority-suggestion | → PrioritySuggestion or null: a Course the student did first in at least 7 of its last 10 choices | A05 R57 (WP11) | ✅ |
| POST | /plans/priority-suggestion | PrioritySuggestionAnswer (`course_id`, `accept`) → 204: yes = its open tasks become high priority and the plan follows; either way quiet for 14 days; another student's Course → `404` | A05 R57 (WP11) | ✅ |
| GET | /sessions?start=YYYY-MM-DD&end=YYYY-MM-DD | → list[StudySession] of the current plan | SCH-01 | ✅ |
| POST | /sessions | SessionCreate → StudySession (manually create a session; `TASK_DONE` 400 for a done task, `SESSION_CONFLICT` 409 when the time breaks a scheduling rule) | SCH-01 | ✅ |
| PATCH | /sessions/{id} | SessionUpdate → StudySession; also for sessions of a Book (`task_id` null). A moved session gets `by_hand` = true: no automatic replan moves it while its work is open and due later, and it no longer counts as breaking a rule | SCH-06, SCH-09, SCH-10, A05 R36 | ✅ |
| DELETE | /sessions/{id} | → 204 (deletes an individual study session) | SCH-01 | ✅ |
| GET | /dashboard/today | → TodayView; `rest_day` = true on a rest day (show "Study today"); `lesson_hours` = today's exams on a class. The first visit of a day plans again what was not done, and fills a day without missions | DSH-01, DSH-02, A05 R6, R38 | ✅ |

**Automatic replans (A05, R44, R56; seam S10 `planner.service.replan`).** Once a student has a plan,
these requests fit it to the change, in place (same plan id and version, sessions that stay or move
keep their ids), and `GET /plans/current` says what moved: a task is created, deleted, or edited in
something the planner reads; free time; study preferences other than the look; a session marked missed,
partial, or with another time than planned; a Course archived or opened again; a scheduled Book or
asset. Today's missions stay and new sessions start tomorrow, unless a deadline needs today. Rules are broken only
when that is not enough (docs/planner.md Step 4b). When all
of today's sessions are done, the next ones come forward (R37). `PlanChange.reason` is one of
`new_plan`, `new_day`, `task_changed`, `free_time_changed`, `settings_changed`, `session_marked`,
`day_done`, `study_today`, `book_changed`, `course_changed`, `rules_checked` (AI found a milder plan). Drag, lock, adding and deleting a
session start no replan.

## Library & retrieval (owner: member 3)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /files | multipart `file`, `folder_id?`, `course_id?` → StoredFile 202 (status=processing). Photos (png/jpg/jpeg/webp) are read by the AI; `ocr_confidence` is set, failure without AI = `failed` + Retry. Code files (py, js, ts, ..., sh; LIB-14) are chunked at line ends (`Chunk.line_start`/`line_end`); txt/md/code text is stored as UTF-8 (a BOM is dropped, legacy cp1258 Vietnamese is converted) | LIB-01, LIB-02, LIB-13 | ✅ |
| GET | /files?folder_id=&course_id=&tag= | → list[StoredFile] (files needing review > 7 days unopened first) | LIB-04 | ✅ |
| GET | /files/{id} | → StoredFile | LIB-05 | ✅ |
| POST | /files/{id}/open | → StoredFile (updates `last_opened_at`, clears `needs_review`) | LIB-05 | ✅ |
| PATCH | /files/{id} | StoredFileUpdate → StoredFile | LIB-04, LIB-07 | ✅ |
| DELETE | /files/{id} | → 204 (removes chunks + FTS rows + disk file) | LIB-07 | ✅ |
| GET | /files/{id}/download | `?inline=true` → shown in the page (PDF and photos only; other types are always saved) · → original bytes | LIB-07, LIB-05 | ✅ |
| GET | /files/{id}/pages/{page} | → PageText | LIB-05, CHT-03 | ✅ |
| POST | /files/{id}/retry | → StoredFile 202 (only a `failed` file; otherwise 409 `FILE_NOT_FAILED`) | LIB-02 | ✅ |
| GET | /files/{id}/summary | → FileSummary (generated once, cached) | LIB-08 | ✅ |
| GET | /files/{id}/cheat-sheet | → FileCheatSheet (extracted LaTeX formulas & definitions) | LIB-08 | ✅ |
| PATCH | /files/{id}/cheat-sheet | FileCheatSheetUpdate → FileCheatSheet (add/remove formulas & terms) | LIB-08 | ✅ |
| GET | /storage | → StorageUsage | LIB-09 | ✅ |
| GET | /chunks/{id} | → Source (file, page, snippet; 404 "Source no longer available") | EXM-10, CHT-03 | ✅ |

## Exams (owner: member 4)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /exams | → list[Exam] (`question_count`, `verified_count` are counted, not from settings) | EXM-12 | ✅ |
| POST | /exams | ExamCreate → Exam 201 (status=draft, questions generated, all unverified). **v2:** instead of `source_file_ids` send `source_book_ids`, `source_asset_ids` or `whole_course` + `course_id`: the rules write the questions (A07), no AI needed; `settings.personalized` (default true) asks more about weak assets and repeats old mistakes; the exam gets `level` and `star_value` (A09); difficulty and `target_level` that contradict → `422 VALIDATION_ERROR` with `details.allowed_levels`; fewer than 5 questions → `422 NOT_ENOUGH_CONTENT` | EXM-01–03, EXM-15 | ✅ |
| POST | /exams/weak-topics | WeakExamCreate → Exam 201 (ready; copies of existing questions from topics under 70 % over their last 10 answers, 30 days; `NO_WEAK_TOPICS` without history). No AI | EXM-20 | ✅ |
| GET | /exams/{id} | → Exam | EXM-04 | ✅ |
| DELETE | /exams/{id} | → 204 | LIB-10 | ✅ |
| POST | /exams/{id}/duplicate | – → Exam 201 (copy with the questions that were not dropped) | LIB-10 | ✅ |
| PUT | /exams/{id}/felt-level | FeltLevel → Exam: how hard a finished exam felt, its level and star value follow; not finished → `409 ATTEMPT_NOT_SUBMITTED` | A09, A10 (WP08) | ✅ |
| POST | /exams/{id}/questions | QuestionCreate → QuestionReview 201 (own question, edited=true, status=verified) | EXM-05 | ✅ |
| POST | /questions/{id}/regenerate | – → QuestionReview (new question from the same passage, unverified again) | EXM-04 | ✅ |
| GET | /exams/{id}/questions | → list[QuestionReview] (owner review; `correct_answer` and `explanation` are null while `status=unverified`) | EXM-04, EXM-16 | ✅ |
| PATCH | /questions/{id} | QuestionUpdate → QuestionReview (sets edited=true; `QUESTION_HIDDEN` while unverified) | EXM-04, EXM-16 | ✅ |
| DELETE | /questions/{id} | → 204 | EXM-04 | ✅ |
| GET | /questions/{id}/source | → Source (`snippet` = the one sentence of the passage that best matches the question and its answer) | EXM-21 | ✅ |
| GET | /questions/{id}/references?limit=3 | → list[Source] (smart cross-references: primary source first when available, plus top matching lecture pages via hybrid retrieval; 1–5 items) | EXM-21, LIB-06 | ✅ |
| POST | /questions/{id}/why | WhyRequest `{answer}` → WhyExplanation (`text`: why the key is right and the student's answer is not, written by the AI from the source passage and stored per answer; `sentence`; `from_ai=false` → the stored explanation when the AI is down) | EXM-22 | ✅ |
| POST | /questions/{id}/report | QuestionReport → QuestionReview (status=reported; with `attempt_id` that attempt stops counting the question and its score is recounted) | EXM-17 | ✅ |
| POST | /questions/{id}/recheck | – → AnswerProposal (the AI answers again from the source passage without seeing the stored answer; `agrees`, `supported` are computed by code; saves nothing; 503 without AI) | EXM-17 | ✅ |
| POST | /questions/{id}/resolve | QuestionResolve → QuestionReview (`keep` → verified; `fix` → new answer, first answer kept in `original_answer`, verified; `reject` → never asked again) | EXM-17 | ✅ |
| POST | /exams/{id}/publish | – → Exam (status=ready; EXAM_EMPTY if none) | EXM-04 | ✅ |
| POST | /exams/{id}/attempts | AttemptCreate (optional, default `practice`) → AttemptPublic 201 (returns the open attempt of that mode: resume; publishes a draft). `exam` asks only verified questions, reworded and shuffled (`NOT_VERIFIED` if none); `survival` shuffles | EXM-06, EXM-07, EXM-16, EXM-18, EXM-23 | ✅ |
| GET | /attempts/{id}/questions | → list[QuestionPublic] (**no answers**; the attempt's own copy, in the order asked) | EXM-06 | ✅ |
| GET | /attempts/{id}/revealed | → list[Question] (only questions already checked in this attempt, for resuming practice) | EXM-16 | ✅ |
| PUT | /attempts/{id}/answers | AnswerSubmit → AttemptPublic (autosave one answer and its `sure` mark; v2: `certainty` sure / not_sure / dont_know wins over `sure`, `time_ms` = time taken; "dont_know" is graded as wrong; `ANSWER_LOCKED` once checked) | EXM-06, EXM-07, EXM-19 | ✅ |
| POST | /attempts/{id}/check | AnswerSubmit → AnswerFeedback (practice and survival: grades and locks one answer, returns the full question; the question becomes verified; survival closes itself at the third wrong answer) | EXM-16, EXM-23 | ✅ |
| POST | /attempts/{id}/photo | multipart `question_id`, `file` (PNG/JPG/WEBP ≤ 8 MB) → OcrResult (an essay answer read from a photo, for the student to check; nothing saved; `UNSUPPORTED_FILE` 415, `FILE_TOO_LARGE` 413, `AI_UNAVAILABLE` 503) | EXM-25 | ✅ |
| POST | /attempts/{id}/submit | – → AttemptResult (grades what is not graded yet; `attempt.reward` = coins paid) | EXM-08, PRG-06 | ✅ |
| POST | /attempts/{id}/retry | – → Exam 201 (missed questions, shuffled) | EXM-11 | ✅ |
| POST | /attempts/{id}/mistakes | WrongAnswersAsset → Asset 201: the wrong answers as a quiz or flash-card asset, in the Book most of them come from or `book_id`; nothing wrong → `409 EXAM_EMPTY` | WP08 | ✅ |
| GET | /attempts?exam_id= | → list[AttemptPublic] (a timed real exam left open past its limit is closed here) | EXM-12 | ✅ |
| GET | /attempts/{id}/result | → AttemptResult (only after submit; from the attempt's own copy of the questions, so later edits do not change it; `certainty`, `best_streak`, `record_streak`, `lives_left`) | EXM-10, EXM-19, EXM-23 | ✅ |

## Chat (owner: lead)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| POST | /chat | ChatSend → Response (incl. `decided_by`); `ChatSend.guided=true` = guided tutor mode: reads up to the last 16 messages (9000 characters), one step per turn (v1.9, ADR 0009); Route `web` (v1.10, ADR 0011): `Response.web_sources` = `WebSource {title, url, snippet}` link chips, also returned by `GET /conversations/{id}/messages`; `Response.parts` (v1.17) = typed blocks around `text`, kinds `text`, `term_block`, `unit_progress`, `unit_quiz`, `action`, `revisit_offer`, `choices`, `safety_banner` (a pressed chip is sent back as `ChatSend.choice {part_id, value}`); `Response.ai_calls` (v1.21) = `AiCallTrace {step, tier, provider, fallback, ok}`, one per AI call of the answer, shown in "Why this answer?" (CHT-11, ADR 0016); `revisit_offer` = `RevisitOfferPart {id, text, topic, slot, card}`: a one-line offer to review later whose `card` is a `task_confirm` for a self-study task, nothing is saved until Save, and its decline chip (`choice {part_id: "rv", value: "decline"}`) stores the decline for the conversation; `ChatSend.side_of` (v1.22) = with no `conversation_id`, start the new conversation as a side chat of this conversation (`Conversation.parent_id`; a side chat of a side chat joins the same main; 404 `NOT_FOUND` when it is missing or another user's; ignored when `conversation_id` is given): the pipeline adds the main chat's last 12 messages and its lesson's current unit and learned terms as read-only data, and a side chat never starts or moves a lesson, drill or solve | CHT-01–07, CHT-10, CHT-14, CHT-19, EXM-15, IDEA-001 P5 | ✅ |
| POST | /chat/stream | ChatSend → `text/event-stream` of `ChatStreamEvent {kind, step, text, code, response}` (v1.14, ADR 0014): `status` steps, `delta` answer pieces, `replace` when the checks rewrote the answer, then `done` with the same Response as POST /chat (stored the same way), or `error` {code, text} (`code` from the error table, `INTERNAL_ERROR` for an unexpected failure). Rate limit (429) and an unknown conversation (404) are normal JSON errors before the stream starts | CHT-01 | ✅ |
| GET | /chat/suggestions | → list[str] (4 prompts from rules, not the LLM) | CHT-13 | ✅ |
| GET | /conversations?q= | → list[Conversation] (pinned first, newest first); side chats (`parent_id` set) are not listed (v1.22) | CHT-08, CHT-19 | ✅ |
| GET | /conversations/{id}/messages | → list[Message] | CHT-08 | ✅ |
| PATCH | /conversations/{id} | ConversationUpdate → Conversation | CHT-08 | ✅ |
| DELETE | /conversations/{id} | → 204 (also deletes its RequestLog rows, and its side chats with their messages and logs) | CHT-08, CHT-19 | ✅ |
| POST | /messages/{id}/feedback | Feedback → 204 (upsert). The body's `message_id` must equal the path id: a different one is `422 VALIDATION_ERROR` (`details` = `[{field: "message_id", msg}]`); a missing message is `404 NOT_FOUND` | CHT-09 | ✅ |
| GET | /chat/conversations/{id}/side | → list[Conversation]: the side chats of that main conversation, newest first (404 when the conversation is missing or not the user's) | CHT-19 | ✅ |
| GET | /chat/conversations/{id}/lesson | → LessonView (the plan tree, time estimates, learned terms; 404 when no lesson; server-only fields omitted) | CHT-17 | ✅ |

### Action cards (`Response.action`)

The chat never changes data itself. It returns a card; the **user's button press calls the normal
module endpoint** with the card's payload. One write path per object.

| `type` | `payload` | Button → endpoint |
|---|---|---|
| task_confirm | `{"tasks": [TaskCreate, ...], "warnings": [str]}` | "Save" → `POST /tasks` per task, then `POST /plans/generate` |
| plan_preview | `{"plan": StudyPlan}` | **No longer made (v2 WP20)**: "plan my week" is a butler plan (`plan.refresh`); only old stored messages still hold this card |
| exam_settings | `{"exam": ExamCreate, "warnings": [str]}` (fields editable on the card) | "Create" → `POST /exams` |
| task_update | `{"op": "task_done" \| "task_deadline" \| "task_priority", "task": Task, "changes": {status \| deadline \| priority}}` | "Confirm" → `PATCH /tasks/{id}` with `changes` (CHT-02, SCH-08) |
| task_delete | `{"task": Task, "sessions": int}` (future planned sessions removed too) | "Delete" → `DELETE /tasks/{id}` (CHT-02, SCH-08) |
| session_change | `{"op": "session_move" \| "session_skip", "session": StudySession, "task_title": str, "move": {on_date, start, end} \| null}` (`start`/`end` null when no free time fits) | Move: "Move" → `PATCH /sessions/{id}` with the (editable) day and time (SCH-09); skip: "Skip session" → `DELETE /sessions/{id}`, then "Update my plan" → `POST /plans/generate` |
| task_pick | `{"op": ChatActionOp (absent when it picks a task for a session_create), "options": [{"label": str, "card": ActionCard}]}` (max 5) | a button shows that option's own card; nothing is called yet |
| session_create | `{"task_id": int \| null, "task_title": str, "on_date": date, "start": time, "end": time}` (one study session, S22; day and time editable on the card). When the message names no task the card is a `task_pick` with one `session_create` option per open task, so `task_id` is only null when the student has no open task | "Create" → `POST /sessions` with `SessionCreate` (`locked: true`) (CHT-14, SCH-01) |
| schedule_draft | `ScheduleDraft` (`op`: task_done \| task_deadline \| task_priority \| session_move \| session_skip, `task_id`, `session_id`, `title`, `task_patch`, `session_patch`). Also the `card` of a `task_pick` option | Nothing is written when the card appears: the schedule page shows it as a draft. Buttons Undo / Save; Save → `PATCH /tasks/{id}` with `task_patch`, `PATCH /sessions/{id}` with `session_patch`, or `DELETE /sessions/{id}` for `session_skip` (CHT-02, ADR 0019) |
| exam_settings + `"quiz": true` | `{"exam": ExamCreate (5 questions), "warnings": [], "quiz": true}` | "Start" → `POST /exams`, `POST /exams/{id}/attempts` (practice); each question is graded by `POST /attempts/{id}/check`, shown one at a time in chat (CHT-06, EXM-16) |

`warnings` holds out-of-range or guessed values to show on the card (EXM-15: never silently changed).

**Removed in v2 WP20 (D24, D25, D26):** the chat's file lessons, cram drills and unit quiz (`POST /chat/lessons/{id}/quiz`; the Lecture module has them); `GET /chat/conversations/{id}/lesson` stays for the guided-solving tree of "answer or learn?"; the plan accept route (`POST /plans/{id}/accept`) and "What should I study now?" (`GET /dashboard/next`); the chat's schedule confirm cards (task, session, plan preview) — schedule commands in the chat now go to the butler, which describes the plan and acts after the student's own-words yes (only the one-study-session card of S22 stays); coins, wallet, shop and boosts (`/progress/wallet`, `/progress/shop…`, `/attempts/{id}/fifty-fifty`), `best_streak` / `record_streak` of attempt results, guest and demo sign-in (`/auth/guest`, `/auth/demo`), Library folders (`/folders…`) and Library search (`GET /search`; asset search is `GET /assets/search`). The file engine (`/files…`) stays under exams and chat.

## Notifications (owner: member 5)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /notifications | → list[Notification] (runs the student's due lazy jobs first (v2, D8, `src/core/jobs.py`), then creates due reminders/alerts; last 30 days, newest first; poll about once a minute). A deadline that cannot be met is told however far it is, and so are rest times, rest days, class buffers, short breaks and long days the plan used for a deadline (v2 WP11). After 20:00 on a low day (not a rest day, not a brand-new student) one `low_day` reminder (D16, v2 WP12) | NTF-01–03, v2 WP02 | ✅ |
| POST | /notifications/{id}/read | → 204 | NTF-03 | ✅ |
| POST | /notifications/read-all | → 204 | NTF-03 | ✅ |

## Progress (owner: member 2)

| Method | Path | Body → Response | UC | Status |
|---|---|---|---|---|
| GET | /progress/week?start=YYYY-MM-DD | → WeekProgress (Monday first, `has_data`, `streak_days`) | PRG-01, DSH-06 | ✅ |
| GET | /progress/topics | → list[TopicMastery] (`accuracy` null below 3 answers, last 30 days; reported answers and dropped questions are left out) | PRG-02 | ✅ |
| GET | /progress/mastery | `?course_id=&book_id=&weak_only=` → list[TopicState], weakest first: mastery per asset the student answered questions on; `review_first` = the weak asset a weak topic builds on | A08 (WP07) | ✅ |
| GET | /progress/stars?start | StarProgress: the stars of a week (Monday first) with a label per day and for the week, today, total, the streak, and the levels in force. Private to the student | A15, A04 (WP09) | ✅ |
| GET | /progress/daily?day=YYYY-MM-DD | → DailyProgress (today by default): `minutes` studied (A22) and `minutes_confidence`, `stars`, `label`, `rest_day`, `streak`, `questions` answered, `tests_done`, `assets_made`, missions `done` / `left` (show the first, the rest behind "detail") | A18 (v2 WP12) | ✅ |
| GET | /progress/weekly?start=YYYY-MM-DD | → WeeklyProgress: the 7 dailies (Monday first) and their sums, the week's `label`, `minutes_change` / `stars_change` against the week before (null without one), the 3 `weak_topics`, `flagged_book_ids` (an asset needs review), `keep_rate` (missions done as planned), `tasks_done` | A18 (v2 WP12) | ✅ |
| GET | /progress/habits | → HabitProfile of the last 28 days: `usual_start` / `usual_end` (medians), `session_minutes`, `keep_rate`, `study_days`, `confidence` = days / 28 | A18 (v2 WP12) | ✅ |
| POST | /study-time | StudyTimeCreate (`started_at`, `ended_at` with time zone, at most 12 h; optional `session_id`, `book_id`, `asset_id`) → StudyTimeEvent 201: the focus timer stopped. Its real minutes replace a mission's planned minutes; at most 180 min per event; the day is the local day of the start. Feeds A01's personal time estimate (minutes per asset) and the asset's `last_studied_at` | A22 (v2 WP12) | ✅ |
| POST | /study-time/timer-start | TimerStart (`session_id`) → 204: starting the timer before missions planned earlier today is noted as "chose X over Y" (R57); another student's mission → 404 | A22, A05 R57 (v2 WP12) | ✅ |
| GET | /study-time?start=YYYY-MM-DD&end=YYYY-MM-DD | → list[StudyTimeDay] (1–62 days, else 422): `minutes` with overlaps counted once (timer, missions done = planned length / partial = told minutes or half, exams start → submit capped at 3 h), `measured_minutes`, `confidence`, `by_course` (0 = no Course) | A22 (v2 WP12) | ✅ |
| GET | /progress/courses | → list[CourseProgress] | PRG-03 | ✅ |
| GET | /progress/readiness | → list[CourseReadiness] (per course with exams: `percent` = mean level over the course's question topics, a topic without answers counts 0; null before the first answer; `weakest` = up to 3 answered topics; exams without a course form the last row) | PRG-05 | ✅ |

## System

| Method | Path | Response | Status |
|---|---|---|---|
| GET | /health *public* | `{"status": "ok", "llm_provider": "stub"}` | ✅ |
