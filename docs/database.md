# Database

**SQLite**, one file: `data/studymate.db` (git-ignored). No server, no account, nothing to install:
Python includes SQLite. Each teammate has their own local database. The shared truth is the code
(`src/models/tables.py`) and the demo seed, not a shared database file.

## How tables are created

`src/db.py::init_db()` runs at app start: `Base.metadata.create_all()` plus the FTS5 table
`chunks_fts`. It creates missing tables but **never alters existing ones**.

After pulling a schema change: stop the backend and delete `data/studymate.db` (dev data is
throwaway). If the team later needs to keep data across schema changes, add Alembic by ADR.

## Tables

| Table | Schema | Notes |
|---|---|---|
| users | User | internal columns: `failed_logins`, `locked_until` (ACC-02 lockout) |
| auth_sessions | AuthSession | PK `token_hash` = SHA-256 of the cookie token; the raw token is never stored |
| password_resets | (internal) | `token_hash`, `expires_at` (30 min), `used` |
| study_preferences | StudyPreferences | PK user_id, created with the user |
| notification_preferences | NotificationPreferences | PK user_id, created with the user |
| courses | Course | |
| free_slots | FreeSlot | weekly (`weekday`) or one-off (`on_date`) |
| tasks | Task | |
| study_plans | StudyPlan | `sessions` live in study_sessions |
| study_sessions | StudySession | |
| folders | Folder | |
| files | StoredFile | internal: `storage_path` (data/uploads/<user_id>/<file_id>.<ext>), `summary` (cached LIB-08) |
| chunks | Chunk | `embedding` JSON list or null |
| chunks_fts | (FTS5) | external-content index over chunks.text; maintained by retrieval.search |
| exams | Exam | `settings` JSON = ExamSettings |
| questions | Question | |
| attempts | Attempt | `answers` JSON = list[Answer] |
| conversations | Conversation | |
| messages | Message | `sources`, `action` JSON |
| feedback | Feedback | one per message (upsert) |
| notifications | Notification | unique (user_id, dedupe_key) |
| request_logs | RequestLog | one per chat request; deleted with its conversation |
| safety_events | SafetyEvent | red-team log |

## Rules

- Every user-owned row has `user_id`; queries always filter by it.
- Foreign keys are enforced (`PRAGMA foreign_keys=ON`); deleting a user cascades everything.
- Deleting chunks: call `retrieval.search.remove_chunks` **before** deleting the rows, so the FTS
  index stays in sync.
- Datetimes are stored as UTC through `UTCDateTime`; passing a naive datetime raises an error.
- Inspect the database: `python -c "import sqlite3; c=sqlite3.connect('data/studymate.db'); print(c.execute('select name from sqlite_master').fetchall())"`
  or the free "DB Browser for SQLite" app.
