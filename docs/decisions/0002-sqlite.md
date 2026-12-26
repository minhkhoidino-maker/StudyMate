# 0002. Database: SQLite, no server

Date: 2026-10-25 · Status: accepted · Decider: lead

## Context
Nobody on the team should need a cloud account or a database server to run the project. Data volume is tiny
(one class, a few hundred files). Keyword search with Vietnamese diacritics is required (LIB-06).

## Decision
SQLite file `data/studymate.db`, tables created by `init_db()`, keyword search with the built-in FTS5
extension (`unicode61 remove_diacritics 2`). Embeddings stored as JSON in `chunks.embedding`.

## Consequences
- Zero setup, works offline, file is git-ignored; each teammate has their own data.
- No migrations: delete the dev database after a schema change. Add Alembic by a new ADR if needed.
- Vector search is a Python loop over at most a few thousand chunks, fine at this scale.
- Rejected: PostgreSQL/Supabase (needs accounts/servers), a separate vector DB (unnecessary complexity).
