# Code packaging plan (submission package 02)

For the lead. Nothing in the repository has been changed or committed. I tested this plan on a
copy made from commit `e1398c0`: it installs in a new environment, starts from `.env.example`,
builds the frontend, and passes 1,821 tests (5 skipped) once `numpy` is added (step 1).

## Recommendation

**Submit a clean ZIP (or a new repository) exported from `main`. Keep the current private repository
unchanged.** Deleting the AI files on `main` would not hide them, because Git history still shows
them. It would also take away files the team still uses. Do not rewrite history: it is your
contribution evidence for package 07.

`submission/build_package.py` makes the export. It keeps only listed files, so a new internal file
stays out by default.

## What stays out

| Left out | Why |
|---|---|
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | Instructions for AI tools |
| `.claude/` | AI skills and editor settings |
| `docs/agents/` | Working notes and handoffs of AI agents |
| `docs/v2/` except the algorithm notes | AI instructions, beacon, personal notes, build plan |
| `docs/ideas.md`, `.github/` | Internal backlog and pull request form |
| `LOGBOOK.md` | Belongs in package 07, not here |
| `.env`, `data/`, `node_modules/`, `.venv/` | Never tracked: secrets, private data, installed files |

**Keep `src/ai/prompts/`.** They look like AI instructions, but the app needs them to run. They also
show the AI-role design that the rubric grades.

**Do not hide that AI was used.** The brief asks for "a short record of how AI tools were used and
verified" in package 07, and your logbook already has it. The report says this in one short
section (Section 9). Leaving out tool settings is normal clean-up; leaving out the record could
look like concealment.

## New layout

```
StudyMate/
├─ README.md   .env.example   requirements*.txt   pyproject.toml   alembic.ini
├─ src/        backend, unchanged
├─ frontend/   web interface, unchanged
├─ alembic/    database migrations
├─ tests/      same folder names as src/
├─ eval/       cases, scripts, results
├─ demo/       was docs/demo/
└─ docs/
   ├─ StudyMate_Source_and_Demo_Report.pdf   StudyMate_How_to_Use.pdf
   ├─ architecture, api, database, planner, evaluation …
   ├─ algorithms/   was "docs/v2/04 Algorithms/", names without spaces
   ├─ decisions/    the ADRs
   └─ diagrams/
```

I advise against moving folders inside `src/`. It is already one folder per capability, and moving
it now would change imports in many files for no visible gain.

## Steps

### 1. Fix on `main` first (small PR)

| # | Fix | Why |
|---|---|---|
| 1 | Add `numpy` to `requirements.txt` | **Must.** 7 tests fail on a fresh computer without it |
| 2 | Store the old planner as a file for `eval/v2/a05_planner.py` | **Must.** It reads commit `168ef1d` from Git, so it crashes in a ZIP |
| 3 | Choose one default for `LLM_PROVIDER` | README says the app starts offline (`stub`); `.env.example` says `anthropic,gemini` |
| 4 | Save the web libraries inside `frontend/public/` | The page loads Tailwind from a Google *dev* address, plus KaTeX and highlight.js. A demo without internet would look broken |
| 5 | Wrap the long line in `docs/demo/seed_demo.py:25` | The only `ruff` error |

**Bugs a grader would notice** (from the web test on 25 December; I confirmed each cause in the code):

| # | Bug | Where |
|---|---|---|
| 6 | A correct short answer can be marked wrong when AI grading fails, and the page does not say so. This took 59 s | `src/exams/service.py` ~892; result page |
| 7 | New Books and tasks default to 20/12/2026, so new Books are "Late" at once | `frontend/index.html` 5001, 5894 |
| 8 | Reloading a Whiteboard opens the wrong Book, so edits could go to the wrong place | `api.js` 4894 |
| 9 | "Added study session" appears when the server refused it | `api.js` 49, 3978 |
| 10 | "Save Student Profile" saves nothing | `index.html` 28855 |
| 11 | Quiz "Details" is always empty: `SM.api` should be `window.SMApi` | `index.html` 6244 |
| 12 | Invented data shown as the student's own: "+18% vs last week", peak focus time, first-minute notifications | `index.html` 25590, 25647, 26117 |

**A07 needs a decision.** The rule-based question generator is no longer used: exams are written by AI and
return an error when AI is off. Your engineering report (sections 2.1, 5.2 and 7.2) and `docs/api.md` still say exams
work without AI. Either connect A07 again as the fallback, or correct both texts.

After you fix a bug, delete its row from Section 8 of the report and its tip from the guide.

### 2. Update the text files

- **README.md:** replace it with `submission/README.md`. The current one points to `AGENTS.md` first and
  still says "university students" only.
- **docs/architecture.md:** it still describes the React app and version 1. Update it to version 2.
- **docs/frontend-design.md:** keep the file, because the A13 benchmark reads it, but it describes
  the old interface. Mark it as version 1.
- **References to left-out files:** 24 comments in 22 code and test files mention `AGENTS.md`, 12 mention
  `docs/agents/`, 6 mention other `docs/v2/` notes, and 18 kept documents mention left-out files. Write a one-page `docs/engineering-rules.md` from
  the human rules in AGENTS.md (sections 3–7 and 10) and point the comments there.
- **docs/algorithms/:** read these once. Some lines are internal, such as "waiting for the lead's review".

### 3. Export

```powershell
python submission/build_package.py ../StudyMate-submission
```

Copy the two PDFs into its `docs/` folder.

### 4. Check the result, not the original

1. Follow *How to Use* on a computer that has never run StudyMate.
2. Run `pytest`. Expect 0 failures.
3. Search the folder for `AGENTS.md`, `docs/agents` and `BEACON`. Expect nothing.
4. Confirm there is no `.env`, `data/`, `.venv/` or `node_modules/` inside.
5. Run the demo once from an empty database.

### 5. Hand in

- ZIP the folder. If the lecturer wants a link, push the exported folder to a **new** repository with
  a fresh first commit.
- The brief also expects a shared Git repository with issues and PRs. If the lecturer asks to
  see it, give access to the original. The AI files will be visible there, which the course policy allows.

## Your decisions

1. ZIP or new repository? I recommend the ZIP, plus a repository link only if asked.
2. Full names and student IDs: the report has first names only.
