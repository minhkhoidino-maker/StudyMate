# 0005. No background workers: lazy notifications, in-process jobs, local-only extras

Date: 2026-10-26 · Status: accepted · Decider: lead

## Context
The MVP runs as one FastAPI process on a laptop with a SQLite file (ADR 0002). Several use cases
sound like they need schedulers, queues or extra storage: reminders and deadline alerts (NTF-01,
NTF-02), file processing (LIB-02), rate limits (R7), flashcard repetition (EXM-14), private notes
(LIB-12), and schema growth on teammates' existing databases.

## Decision
- **Notifications are created lazily**: `GET /notifications` (polled about once a minute by the
  app) first creates due reminders and alerts. `dedupe_key` + a unique constraint make each one
  appear once. No cron, no worker.
- **File processing** runs as a FastAPI background task in the same process.
- **Rate limits** (guest sign-up per IP, chat per user) are an in-memory sliding window
  (`src/core/ratelimit.py`); they reset when the server restarts.
- **Flashcard progress (EXM-14) and page notes (LIB-12)** are kept in the browser
  (`localStorage`). Cards are built from submitted attempts on the server, so nothing is lost
  except the repetition schedule.
- **New columns** added by schema versions are created on startup by `init_db()`
  (`_add_missing_columns`, additive only). No migration tool.

## Consequences
- Zero extra infrastructure; the demo starts with two commands.
- Reminders appear only while the app is open (browser notifications need the tab). Acceptable
  for a study app; a real deployment would add a scheduler and email (NTF-04).
- Multi-process deployments would need a shared store for rate limits.
- Notes and flashcard progress do not follow the user to another device; moving them to the server
  needs a schema change (`Note`, `FlashcardReview`) reviewed by the lead.
- Renames or type changes still need a manual migration; `_add_missing_columns` never drops data.
