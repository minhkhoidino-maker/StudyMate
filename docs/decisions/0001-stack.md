# 0001. Stack: FastAPI + SQLite + React

Date: 2026-10-25 · Status: accepted · Decider: lead

## Context
The schemas were already written as Pydantic models, the team is 5 students with mixed experience, and the
grading rewards an end-to-end working system and reproducible setup more than scale.

## Decision
- Backend: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2.0.
- Database: SQLite file + FTS5 (see 0002).
- Frontend: React + TypeScript + Vite + Tailwind CSS v4, React Router, TanStack Query, react-i18next, Motion.
- Frontend types are generated from the backend OpenAPI schema (`npm run gen:types`).

## Consequences
- One language for schemas and logic; Pydantic validates every input automatically.
- Two dev processes (uvicorn + vite); Vite proxies `/api` so cookies stay same-origin.
- Rejected: Python-only server-rendered UI (weaker UI, design skills target React); Node backend (would duplicate schemas).
