# 0020. Database: add PostgreSQL via Supabase for shared dev and deployment

Date: 2026-11-29 · Status: proposed (waiting for the lead) · Decider: lead (Khôi) · Author: Quân (M3)

## Context
ADR 0002 chose SQLite for zero-setup local development. The project now needs a shared database
for team collaboration and future deployment. Each teammate currently has their own isolated
`data/studymate.db`; there is no way to share data or test with a production-like database.

## Decision
Add **PostgreSQL** (hosted on **Supabase**, free tier) as a second supported database backend,
selectable via the existing `DATABASE_URL` environment variable. SQLite remains the default for
local development and `pytest` (offline, zero-network).

Key implementation choices:
- `src/db.py` branches on `DATABASE_URL` prefix (`sqlite` vs `postgresql+psycopg`).
- Full-text search: SQLite keeps FTS5 (`chunks_fts`); PostgreSQL uses a `search_vector` tsvector
  column with a GIN index and the `unaccent` extension for Vietnamese diacritics.
- **Alembic** is added for schema migrations (required for shared PostgreSQL databases where
  "delete and recreate" is not acceptable).
- New dependencies: `psycopg[binary]>=3.2` (async-ready Postgres driver), `alembic>=1.13`.

## Consequences
- Teammates without a Supabase project change nothing: `DATABASE_URL` defaults to SQLite.
- Shared/staging/production environments set `DATABASE_URL` to the Supabase connection string.
- Schema changes now generate an Alembic migration alongside the `schemas.py` + `tables.py` PR.
- Tests (`pytest`) always run on SQLite with `LLM_PROVIDER=stub`, keeping them fast and offline.
- File uploads remain on local disk (`UPLOAD_DIR`); a future ADR may move them to Supabase Storage.
- Supersedes: ADR 0002 is not revoked—SQLite remains supported—but is no longer the only backend.
