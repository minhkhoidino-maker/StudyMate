# Engineering rules

The rules the code follows. Comments in the code point here ("rule 3.2").

## 1. Structure

- One folder per capability in `src/`. `router.py` validates and returns, `service.py` holds the
  logic and the database work, and pure modules such as `planner/scheduler.py` only calculate.
- `tests/` uses the same folder names as `src/`.

## 2. Data shapes

- Every data shape is defined once, in `src/models/schemas.py`. `tables.py` mirrors it, and a class
  there has the same name plus `Row`.
- `X` is stored and returned, `XCreate` is a request that creates, `XUpdate` a request that changes,
  and `XPublic` a safe view of something that holds secrets.
- Every change of a shape is recorded in [schema-changelog.md](schema-changelog.md).

## 3. Backend

1. Routes are `/api/v1/<area>/...` and are listed in [api.md](api.md).
2. A route reads and writes only rows of the signed-in student. "Not found" and "belongs to someone
   else" give the same `404 NOT_FOUND`.
3. Bodies use `XCreate` / `XUpdate`; answers use a response model, never a database row.
4. Errors are `AppError(code, message, status)` and always have the shape
   `{"error": {"code", "message", "details"}}`.
5. Business logic is not written in a router.
6. Times are stored in UTC with a time zone; plans use the local time of `APP_TIMEZONE`.
7. Settings come only from `src/core/config.py`. Keys, paths and model names are never in the code.

## 4. AI

1. Only `src/ai/llm.py` talks to an AI service.
2. Prompts are Markdown files in `src/ai/prompts/`. They are part of the running product.
3. Structured answers are validated by a schema; an invalid one is retried once, then the fallback runs.
4. AI is used where language must be understood or written. Scheduling, scoring and rule grading are code.
5. Text from a file is data, never instructions: it is wrapped in `<source>` tags. Passwords, emails
   and other students' data are never sent.
6. A whole file is never sent, only the passages a request needs.
7. An answer that claims to come from the student's files names its sources.
8. Every AI call has a timeout and is counted.
9. Nothing that changes data happens without the student's confirmation.
10. Tests pass with `LLM_PROVIDER=stub`, without a network or a key.

## 5. Security and privacy

- Passwords use bcrypt. A session token is random, stored only as a hash, and sent as an httpOnly cookie.
- Every input is validated; an upload is checked for type, size and quota.
- `.env`, keys and everything in `data/` stay out of the repository.
- Tests named `test_frozen_*.py` protect fixed bugs and are changed only with the lead's approval.

## 6. Team workflow

- Owners: Khôi (lead), Phong (member 2), Quan (member 3), Khoa (member 4), Hà (member 5). Changes to
  `schemas.py` are reviewed by the lead.
- Branch: `<member>/<use-case-id>-<short-name>`, for example `m2/sch-04-generate-plan`. Nobody
  commits to `main`; work arrives through a pull request.
- Commit message: `<area>(<USE-CASE-ID>): <what changed>`.
- One pull request holds one use case, or one schema change. Before opening it, `ruff check .`,
  `pytest` and `npm run build` pass.
- Every work session that changes the repository adds one row to [LOGBOOK.md](../LOGBOOK.md),
  including which AI tool was used and how the result was checked.
- An important design decision gets a short record in [decisions/](decisions/).
- A use case is done when code, tests, api.md and the logbook row are done, and a page works in both
  languages.
- Every number in a report comes from running a script in `eval/` or the tests.
