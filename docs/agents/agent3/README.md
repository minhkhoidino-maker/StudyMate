# Agent 3 (tester): Phase 1, step 1

Bug hunt and test plan on `main` at `9e5fca1` (2026-11-27). No source code was changed; these four
files are the whole output. For Khôi (lead) to review before anything is fixed or frozen.

| File | What is in it |
|---|---|
| [baseline.md](baseline.md) | Commands run and their results, the graph, the contract checks |
| [bug-list.md](bug-list.md) | 25 findings with file:line, call chain, evidence, repro, proposed fix, open-PR flag |
| [test-plan.md](test-plan.md) | The tests to write and freeze per module and use case, and what eval cases must check |

## Baseline in one line

`ruff check` clean · pytest **571 passed / 0 failed** (stub, 79 s) · vitest **35 passed** ·
oxlint **0 errors, 15 warnings** · `npm run build` **OK** (1.37 MB chunk warning) · no CI.
Every one of the 112 API operations matches docs/api.md and the frontend calls, and the generated
TS types are in sync. The green suite hides the bugs below: the stub AI never produces the
inputs that break them.

## Findings

| Severity | Count |
|---|---|
| Critical | 2 |
| Major | 8 |
| Minor | 15 (2 of them suspected) |

No user-isolation gap was found. Ten of the findings are **broken pipelines**: every function is
wired (the graph has no orphan functions, no dead routes), but one step hands the next one the
wrong data.

## Top 5 to fix first

1. **BUG-01 (critical)**: a TXT/MD file (or photo text) with one long paragraph after a line
   break sends `process_file` into an endless loop that eats memory; the file never leaves
   `processing`. Reproduced. One-line fix in `src/library/parsing.py`.
2. **BUG-02 (critical)**: the chat sends the model only the first 300 characters of each
   retrieved 800-character passage (`SearchHit.snippet`), so answers marked "grounded" often
   miss the matched text. Core of CHT-01 / R3.
3. **BUG-04 (major)**: a date without a time zone (from the LLM's `ChatTaskIntent`, or a client's
   `PATCH /tasks`) crashes with 500. Reproduced both ways.
4. **BUG-03 (major)**: `null` in PATCH bodies (`/auth/me`, study preferences, courses,
   conversations) crashes with 500 instead of 422. Reproduced on 7 fields.
5. **BUG-05 + BUG-06 (major)**: chat "move my session" never proposes a time for students without
   a saved free-time grid (reads a different slot list than the planner), and the 1-day deadline
   alert (NTF-02) can never fire. Both reproduced, both small fixes.

Close behind: BUG-07 (private chats still store message text in `safety_events`), BUG-08 (retry on
a ready file wipes the source links of its exam questions), BUG-09 (account delete leaves photo
text on disk), BUG-10 (a DOCX without page breaks is one page, so every citation says p. 1).

Bugs in files of open PRs (**wait for PR**): BUG-03 (the `src/auth/router.py` part and any schema
fix), BUG-04 (only if fixed in `schemas.py`), BUG-09 (`src/auth/account.py`, rewritten by #53),
BUG-16 (`schemas.py`), BUG-17 (the `docs/api.md` part).

## Questions for the lead

1. **BUG-02**: may the chat send the full chunk text (up to 6 × 800 characters, about
   1.2-1.6k tokens) instead of the 300-character snippet? It costs tokens against the free
   tokens-per-minute limits (Groq 8000/min). Or full text for the top 3 only?
2. **BUG-03**: one rule for `null` in PATCH bodies: ignore it in the services (no schema change,
   can go now) or reject it with 422 in `schemas.py` (a schema PR, after #53/#52)?
3. **BUG-08**: retry on a file that is not `failed`: refuse it with 409 and which code? A new code
   (e.g. `FILE_NOT_FAILED`) needs api.md, which #53 is editing.
4. **BUG-11**: may the demo account create a plan preview through the chat, buy/equip in the shop
   and mark notifications read? api.md says only chat and exam attempts may write.
5. **BUG-06**: when a task is created less than a day before its deadline, should it get only the
   1-day alert (my proposal) or both?
6. **BUG-07**: with chat history off, should a SafetyEvent keep the kind and the matched rule only,
   no text? And should SafetyEvents of a deleted account be deleted (today they stay, with
   `user_id = NULL` and the text)?
7. **BUG-12**: which definition of a weak topic wins: accuracy < 60 % over 30 days (dashboard,
   suggestions) or level < 70 % over the last 10 answers (weak-topic exam, readiness)?
8. **Frozen tests**: OK to put them in `tests/<area>/test_frozen_*.py` and to mark tests of
   unfixed bugs `xfail(strict=True)` so main stays green until each fix lands? Or do you want
   them failing on a branch?
9. **BUG-10**: splitting DOCX pages every ~3000 characters changes page numbers of files already
   uploaded until they are processed again. Re-process them, or new uploads only?
10. **BUG-24 / BUG-25** (suspected): may a study session be added in the past (to log time
    already studied)? Should open tasks of an archived course still be planned?
11. **Evaluation**: the pass bars in test-plan.md section 13 are my proposal; please set the real
    ones, and say who writes the held-out red-team cases (evaluation.md asks for someone other
    than the rule author).
