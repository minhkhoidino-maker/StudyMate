# Database

StudyMate supports **two database backends**, selected by the `DATABASE_URL` environment variable:

| Backend | Use for | Setup |
|---|---|---|
| **SQLite** (default) | Local dev, `pytest` | Zero: Python includes SQLite. Each teammate has their own `data/studymate.db` |
| **PostgreSQL** (Supabase) | Shared dev, staging, production | A Supabase project (free tier works). See [ADR 0020](decisions/0020-postgres-supabase.md) |

## Switching between backends

In `.env` (never committed):

```env
# SQLite (default, zero setup):
DATABASE_URL=sqlite:///data/studymate.db

# Supabase Postgres (replace <ref>, <password>, <region>):
DATABASE_URL=postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

## How tables are created

`src/db.py::init_db()` runs at app start: `Base.metadata.create_all()` creates missing tables.

- **SQLite**: also runs `_add_missing_columns()`, `ensure_chunk_autoincrement()`, and creates the
  `chunks_fts` FTS5 virtual table.
- **PostgreSQL**: also creates the `search_vector` tsvector column, GIN index, `unaccent` extension,
  and a trigger that maintains `search_vector` automatically on INSERT/UPDATE.

After pulling a schema change on SQLite: stop the backend and delete `data/studymate.db` (dev data
is throwaway). On PostgreSQL: run `alembic upgrade head`.

## Alembic migrations (PostgreSQL)

```bash
pip install -r requirements.txt          # includes alembic and psycopg
alembic upgrade head                     # apply all pending migrations
alembic revision --autogenerate -m "describe change"   # generate a new migration after editing tables.py
alembic stamp head                       # mark an existing database as up-to-date (first time only)
```

First run on a new, empty Supabase database: run `alembic upgrade head` **before** starting the
backend. If the backend already started once (its `init_db()` created the tables), run
`alembic stamp head` instead, then use `alembic upgrade head` for every later schema change. The
search column, index and trigger are added by `init_db()` on every start, not by Alembic.
Every schema PR that changes `tables.py` also adds a migration
(`alembic revision --autogenerate -m "..."`, generated against a database at `head`).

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
| files | StoredFile | internal: `storage_path` (data/uploads/\<user_id\>/\<file_id\>.\<ext\>), `summary` (cached LIB-08) |
| chunks | Chunk | `embedding` JSON list or null; Postgres adds `search_vector` tsvector (auto-maintained by trigger) |
| chunks_fts | (FTS5) | SQLite only: external-content index over chunks.text; maintained by retrieval.search |
| exams | Exam | `settings` JSON = ExamSettings |
| questions | Question | |
| attempts | Attempt | `answers` JSON = list[Answer] |
| conversations | Conversation | |
| messages | Message | `sources`, `action` JSON |
| feedback | Feedback | one per message (upsert) |
| notifications | Notification | unique (user_id, dedupe_key) |
| request_logs | RequestLog | one per chat request; deleted with its conversation |
| safety_events | SafetyEvent | red-team log |

## Full-text search

| Backend | Method | Diacritics handling |
|---|---|---|
| SQLite | `chunks_fts` FTS5 virtual table, `MATCH` + `bm25()` | `unicode61 remove_diacritics 2` tokenizer |
| PostgreSQL | `search_vector` tsvector column + GIN index, `@@` + `ts_rank_cd()` | `unaccent` extension + `simple` text search config |

Both backends fold Vietnamese diacritics so "giải thuật" matches "giai thuat" and vice versa.

## Rules

- Every user-owned row has `user_id`; queries always filter by it.
- Foreign keys are enforced (SQLite: `PRAGMA foreign_keys=ON`; Postgres: enforced by default).
- Deleting chunks: call `retrieval.search.remove_chunks` **before** deleting the rows, so the FTS
  index stays in sync (SQLite only; Postgres trigger handles it).
- Datetimes are stored as UTC through `UTCDateTime`; passing a naive datetime raises an error.
- Inspect the database:
  - SQLite: `python -c "import sqlite3; c=sqlite3.connect('data/studymate.db'); print(c.execute('select name from sqlite_master').fetchall())"` or "DB Browser for SQLite"
  - Postgres: Supabase dashboard → Table Editor, or `psql` with the connection string
