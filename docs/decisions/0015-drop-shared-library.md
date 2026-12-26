# 0015. Drop the shared course library (LIB-11)

Date: 2026-11-26 · Status: accepted · Decider: lead (Khôi)

## Context
LIB-11 ("Should", member 3) gave every student a read-only course library: files with
`user_id = None`, loaded by `python -m src.seed --shared`, with `source` and `license` shown.
Six places read it: opening a file, the file list (`GET /files?shared=true`), search
(`retrieval.search`), exam sources, the chat's "Find … in my files" button and the passages of an
attached file. The retrieval benchmark also stored its corpus as shared files.

PR #46 (Quan, M3) removed it from opening, listing and search, on the lead's decision. The other
places still used it, so an exam could cite a page that then answered 404, the chat offered a
search that found nothing, and the retrieval benchmark dropped from hit@3 0.75 to 0.00.

**Reason:** _to be written by the lead._

## Decision
- **Every file belongs to one student and only that student sees it.** All file queries use
  `user_id == user.id`: `readable_file` / `owned_file`, `list_files`, `retrieval.search`, the exam
  sources (`exams.service._ready_files`), the chat's `_has_files`, `_opening_passages` and the
  check for attached files still processing.
- **`seed --shared` is removed.** `python -m src.seed --drop-shared` deletes the old shared files
  once (`library.service.delete_shared_files`): rows, chunks, search-index entries and bytes, then
  the empty `uploads/shared` folder. Exam questions made from them keep a null source and show
  "source deleted", as when a student deletes a file (LIB-07). It runs only by hand, after a backup
  of the database file, never on start.
- **No column is dropped** (schema v1.15): on SQLite that means rebuilding the `files` table on the
  live database. `StoredFile.user_id` stays nullable; `source` and `license` stay, unused.
- **The retrieval benchmark** stores its corpus under one benchmark student and searches as that
  student: hit@3 0.75 and MRR@10 0.727 again, the same as before.

## Consequences
- A new student starts with an empty library. The demo account keeps its own copies of the course
  notes (`seed --demo`).
- LIB-11 is marked ⏸ in docs/old-v1/use-cases-old-v1.md. ADR 0010's note that the search button counts shared
  files no longer holds.
- Tests: `tests/library/test_no_shared_library.py` (button, attached file, exam source,
  `--drop-shared`); the shared-library case in `tests/orchestrator/test_routing.py` is removed.
