# INSTRUCTIONS — for every AI session working on StudyMate v2

You are one runner in a **relay**. Khôi and Khoa take turns; each gives this file to their AI.
Only one AI works at a time. You continue exactly where the last runner stopped, and you leave the
work so the next runner can do the same. **Deadline: 22:00 on 2026-12-12.**

The human pastes this to start you:
> Read `docs/v2/INSTRUCTIONS.md` and follow it. Continue the StudyMate v2 rebuild from the beacon.

---

## 1. Start (every session, in this order)
1. `git fetch origin` → `git switch v2` → `git pull --ff-only`. If the working tree is not clean,
   stop and ask the human.
2. Read **`docs/v2/BEACON.md`**: who had the baton, the last checkpoint, the WP in progress and its
   checklist, the hand-off notes.
3. Read **`docs/v2/07 Build/v2 build plan.md`**: section 4 for your WP, section 7 (seams), section 8
   (done).
4. Read `AGENTS.md` (the v2 notice at its top overrides some rules) and
   `docs/decisions/0020-studymate-v2.md`.
5. Read the vault notes listed under **Reads** for your WP. The rules that apply everywhere:
   `docs/v2/00 Start here/Global rules.md` and `docs/v2/06 Decisions/Decisions 2026-12-11.md`.
6. Run the quick check (section 6). If it is red and the beacon does not say why, fix that first.
7. **Take the baton**: in BEACON.md set *Baton* to your human's name + your tool + time, set the WP
   to `doing`, commit `beacon: <name> takes baton at WPxx`, push.

## 2. Work
- One WP at a time, in the order of the beacon. Do not start a later WP while an earlier one is
  `doing` unless the beacon says it is blocked and why.
- Follow the **checklist** of the WP in the beacon. If the WP has no checklist yet, write one first
  (5–10 lines, from plan section 4) and commit it.
- Reuse old code as the plan's KEEP / MOVE / EXTEND / REWRITE says. Read a file before changing it.
- **Algorithms first**: every algorithm is a pure function with a confidence score; AI only through
  `src/ai/llm.py` and only via `referee.review` (seam S6) when confidence is low.
- All data shapes in `src/models/schemas.py`; tables in `tables.py`; schema changes need an Alembic
  migration on the latest head (`alembic heads` must show one head).
- Tests must pass with `LLM_PROVIDER=stub` and no network.
- Frozen tests (`tests/**/test_frozen_*.py`): change only those listed in ADR 0020, and write each
  one in your LOGBOOK row.
- Do not touch `frontend/` (frozen) or the decisions in `docs/v2/06 Decisions/`.
- If something is not decided in the vault: **ask the human, do not guess**. Write the question and
  answer into the beacon's notes.

## 3. Checkpoint (often: after every checklist item, and at least every 45 minutes)
1. Run the tests for the area you touched (+ `ruff check .`).
2. Commit: `<area>(v2-WPxx): <what>` + the attribution line your tool requires. If tests are red,
   still commit, but prefix the message with `WIP:` and write in the beacon what is red and why.
3. Tick the item in the beacon checklist; update *Last checkpoint* (commit hash, time).
4. `git push origin v2`.

Never end a session with uncommitted or unpushed work.

## 4. Hand over (out of tokens, out of time, or the human says "hand over")
Signs you must hand over soon: the conversation is long or was summarized, the tool warns about
context or usage, or the human asks. Hand over **before** you are cut off:
1. Checkpoint (section 3).
2. In BEACON.md fill a new row of the **Hand-off log**: time, from, to (if known), WP and checklist
   position, last commit, test state, **the exact next step** (file + function + what to do),
   traps you found.
3. Set *Baton* to `free — waiting for <other person>`.
4. Add one row at the bottom of the LOGBOOK Entries table (format in LOGBOOK.md; week = Seventh for
   6–12 Dec 2026; "Who" = the human you work for; list frozen tests you changed).
5. Commit `beacon: hand-off after WPxx (<state>)`, push, and tell the human in one short message:
   what is done, what is next, anything they must decide.

## 5. Finish a WP
A WP is `done` only when plan section 8 holds: tests green, confidence + referee for each
algorithm, works with No-AI on, small benchmark in `eval/v2/` with limitations, `docs/api.md`
updated, committed and pushed. Then set it `done` in the beacon (with the commit hash) and move the
next WP to `doing` with a fresh checklist.

## 6. Commands (Windows PowerShell; Git Bash works too)
```powershell
.venv\Scripts\Activate.ps1                 # first: python -m venv .venv; pip install -r requirements.txt
$env:LLM_PROVIDER = "stub"; pytest -q -x tests/<area>
pytest -q                                   # whole suite, before marking a WP done
ruff check .
alembic heads                               # must be one head
alembic revision --autogenerate -m "v2 ..."  # then read and fix the file by hand
alembic upgrade head
uvicorn src.main:app --reload               # http://localhost:8000/docs
```
Secrets (`ANTHROPIC_API_KEY`) live only in `.env`, never in a commit (AGENTS.md §10).

## 7. If the timeline slips
Plan section 2 and 5 give the timeline. If the beacon is more than one WP behind it, **tell the
human at the start of the session**; only the human decides whether to run two WPs at once (plan
section 6). An AI never drops a part on its own: every part is a must.
