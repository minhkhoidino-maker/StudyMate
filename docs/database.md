# Database

StudyMate supports **two database backends**, selected by the `DATABASE_URL` environment variable:

| Backend | Use for | Setup |
|---|---|---|
| **SQLite** (default) | Local dev, `pytest` | Zero: Python includes SQLite. Each teammate has their own `data/studymate.db` |
| **PostgreSQL** (Supabase) | Shared dev, staging, production | A Supabase project (free tier works). See [ADR 0019](decisions/0019-postgres-supabase.md) |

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
| order_pairs | OrderPair | one row per "chose X over Y" (A05, R57); goes with the user |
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

### v2.0 tables (ADR 0020, `docs/schema-changelog.md` v2.0)

| Table | Schema | Notes |
|---|---|---|
| books | Book | owner = `user_id`; `board` JSON = BoardState; trash = `deleted_at` (purged after 30 days) |
| book_members | BookMember | unique (book_id, user_id); the owner has no row (it is `books.user_id`) |
| assets | Asset | `content` JSON = one of the per-format models (key `format`); `measure`, `user_rating`, `source`, `ai_notes` JSON |
| asset_versions | AssetVersion | unique (asset_id, version); kept 30 days |
| asset_links | AssetLink | arrows; unique (from, to, kind); `kind = prerequisite` feeds A08 / A12 |
| star_events | StarEvent | never deleted (stars are effort) |
| answer_logs | AnswerLog | every graded answer from any source (seam S7) |
| mastery_states | MasteryState | the vault's "TopicMastery": unique (user_id, asset_id), topic = source asset |
| referee_logs | RefereeLog | A17; hidden from the student |
| butler_actions | ButlerAction | A20 undo log; `created_ids` = what Undo may delete |
| study_time_events | StudyTimeEvent | A22; `on_date` is the local day; `asset_id` (v2.11) = the asset studied, for A01 |
| lectures, lecture_units, lecture_lessons | Lecture, LectureUnit, LectureLesson | Lecture module |
| quiz_sessions | QuizSession | Quiz game sessions of up to 15 questions; a finished one is a quiz record |
| review_cards | ReviewCard | FSRS state, unique (user_id, question_id) |

Columns added to v1 tables: see the v2.0 entry of `docs/schema-changelog.md`. `questions.exam_id`,
`study_sessions.task_id` and `chunks.file_id` became nullable (question bank, non-task missions,
asset chunks).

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
