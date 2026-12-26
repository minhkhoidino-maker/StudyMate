# StudyMate

A web study assistant for university students: it plans your study week around real deadlines,
answers questions from your own course files with page citations, and builds practice exams from
them. CSC10014 Computational Thinking project, HCMUS 2026 (track A: Intelligent Study Companion).

## Not sure where to start?

You do not need to know programming. These two guides have a picture or an example for every step:

| I want to | Open this guide |
|---|---|
| Install StudyMate and start the demo on my computer | **[StudyMate_Install_and_Run_Demo.pdf](StudyMate_Install_and_Run_Demo.pdf)** (5 pages, about 15 minutes) |
| Know what each screen and button does | **[StudyMate_How_to_Use.pdf](StudyMate_How_to_Use.pdf)** (16 pages, with pictures) |
| Only look at the app, without installing | <https://studymatee.id.vn>. The first visit can take about a minute |

**Getting the files.** The install guide starts from a file called `StudyMate.zip`. Here on GitHub, select the
green **Code** button, then **Download ZIP**. The file is called `StudyMate-main.zip`; the steps are the same.

## Quick start

With [Python](https://www.python.org/downloads/) 3.12 or newer and [Node.js](https://nodejs.org)
22.12 or newer, this installs everything and starts the app with a made-up student and ready
content. No AI key is needed.

```
python run.py --demo
```

Sign in with `demo@example.com` and password `studymate-demo` (this account exists only on your
computer). `python run.py` starts your own empty copy. Live site: <https://studymatee.id.vn>.

## About this repository

> **Working on this repo? Read [docs/engineering-rules.md](docs/engineering-rules.md) first:** structure,
> data shapes, backend, AI use, security and the team workflow.

> **StudyMate v2 (2026-12-12, [ADR 0020](docs/decisions/0020-studymate-v2.md)).** The backend was
> rebuilt around Books and assets, with algorithms first and AI as a checked helper: the
> description is [docs/v2/](docs/v2/), the
> API is [docs/api.md](docs/api.md) and [docs/openapi.json](docs/openapi.json) (for the new UI),
> benchmarks are in [eval/v2/](eval/v2/README.md). The UI is the design team's v9 studio file
> (`frontend/index.html`), wired to the API by `frontend/public/studio/api.js`
> ([ADR 0022](docs/decisions/0022-v2-ui-v9-studio-file.md)); the old React frontend was removed.
> Local OCR is optional: `pip install -r requirements-ocr.txt`, then
> `pip install --no-deps vietocr==0.3.13`.

## Run it locally, step by step

No database server, Docker or cloud account is needed. Everything runs on your computer.

### Step 1: install the tools (once per computer)

You need **Git**, **Python 3.12 or newer** and **Node.js 20 or newer** (the LTS version).

**Windows**: easiest in PowerShell (it uses `winget`, which comes with Windows 10/11):

```powershell
winget install Git.Git
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
```

Or download the installers: [git-scm.com](https://git-scm.com/downloads),
[python.org](https://www.python.org/downloads/) (**tick "Add python.exe to PATH"** on the first
screen), [nodejs.org](https://nodejs.org/) (LTS).

**macOS**: install [Homebrew](https://brew.sh), then `brew install git python@3.12 node`.

**Then close and reopen the terminal** (new programs are only found in a new window) and check:

```bash
git --version      # any version
python --version   # 3.12 or newer   (macOS: python3 --version)
node --version     # v20 or newer
npm --version      # comes with Node
```

### Step 2: get the code (once)

```bash
git clone https://github.com/minhkhoidino-maker/StudyMate.git
cd StudyMate
```

### Step 3: set up the backend (once)

Run these from the project folder (the one with `README.md`):

```bash
python -m venv .venv                 # macOS: python3 -m venv .venv
```

Activate it. **Do this in every new terminal before running backend commands**; the prompt then
starts with `(.venv)`:

| Terminal | Command |
|---|---|
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows cmd | `.venv\Scripts\activate.bat` |
| Git Bash | `source .venv/Scripts/activate` |
| macOS / Linux | `source .venv/bin/activate` |

Then install the packages and create your settings file:

```bash
pip install -r requirements.txt
copy .env.example .env               # macOS / Linux / Git Bash: cp .env.example .env
```

### Step 4: set up the frontend (once)

```bash
cd frontend
npm install
cd ..
```

### Step 5: run it (every time)

Use **two terminals**, both in the project folder:

```bash
# Terminal 1: backend (activate .venv first, see the table above)
uvicorn src.main:app --reload        # API docs: http://localhost:8000/docs

# Terminal 2: frontend
cd frontend
npm run dev                          # the app: http://localhost:5173
```

Open **http://localhost:5173** and create an account (or use the demo above). Stop a
server with Ctrl+C.

### After you pull teammates' changes

New packages may have been added. Run both again (they are quick when nothing changed):

```bash
pip install -r requirements.txt      # with .venv active
cd frontend && npm install && cd ..
```

New database columns are added automatically when the backend starts. If the backend still
complains about the database, stop it and delete `data/studymate.db` (you lose only local test data).

### If something goes wrong

Pictures of each step, and more answers, are in the
[install guide](StudyMate_Install_and_Run_Demo.pdf) (page 5) and the
[user guide](StudyMate_How_to_Use.pdf) (page 16).

| You see | Fix |
|---|---|
| `python` opens the Microsoft Store, or "not recognized" | Reinstall Python with "Add python.exe to PATH" ticked, or turn off *Settings → Apps → App execution aliases → python.exe*. Reopen the terminal |
| `npm` / `node` / `git` "not recognized" | Close and reopen the terminal (or VS Code) after installing |
| PowerShell: "running scripts is disabled on this system" | Run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again |
| `ModuleNotFoundError` or `uvicorn` not found | `.venv` is not active in this terminal: activate it, then `pip install -r requirements.txt` |
| `ZoneInfoNotFoundError: Asia/Ho_Chi_Minh` | `pip install -r requirements.txt` (installs `tzdata`, needed on Windows) |
| Frontend shows "Cannot reach the server" | The backend (terminal 1) is not running or crashed; read its error |
| `address already in use` / port 8000 or 5173 busy | Another copy is still running; close that terminal, or restart the computer |
| `.env` problems | The file must be named exactly `.env` (not `.env.txt`) and sit next to `README.md` |

## Turning on real AI answers (optional)

**Do I need this?** No. Out of the box the app runs in **offline mode** (`LLM_PROVIDER=stub`):
sign-in, routing, file search, citations, the planner and grading all work. The parts that need
an AI to *write* fall back safely: chat answers quote the matching passages (`[stub AI] ...`),
exam questions are simple fill-in/choice questions built from your files, summaries use key terms.
**Photos of handwritten notes (LIB-13) can only be read with the AI on.** Turn the AI on when you work on or demo those parts.

The app uses Google Gemini, which has a free tier. Each teammate uses **their own** key.

**Step 1: get a key (about 2 minutes, free, no credit card)**
1. Go to https://aistudio.google.com/apikey and sign in with a Google account.
2. Click **Create API key** (accept the terms if asked; pick any project or let it create one).
3. Copy the key. It is a long string starting with `AIza...`. Treat it like a password.

**Step 2: put the key in `.env`**

`.env` is your private settings file in the repo root. You created it with the `copy` command
above; if not, run `copy .env.example .env` now. Open `.env` in your editor and change these two lines:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIza...paste-your-key-here
```

Save the file. `.env` is listed in `.gitignore`, so git will not upload it. **Never** paste the
key into any other file, a commit, a chat or a screenshot. If a key leaks, delete it on the same
page and create a new one.

**Step 3: restart the backend, then check**

Settings are read only when the backend starts, so stop `uvicorn` (Ctrl+C) and start it again.
Then, in a terminal with `.venv` active, from the project folder:

```bash
python -m src.ai.check
```

It tests every AI feature the app uses (one tiny request each) and never prints your key.
**Working** looks like this:

```
Provider: gemini   chat model: gemini-3.5-flash
  PASS  API key                set (39 characters)
  PASS  Text (chat answers)    'Ready'
  PASS  JSON (routing, exams)  text='5'
  PASS  Embeddings (search)    3072 numbers per text
  PASS  Images (photo notes)   confidence=0.0
5/5 AI features work. LLM calls made: 3
```

If a line says `FAIL`, the text after it is the reason; look it up in the table below. If the
first line says `Provider: stub`, `.env` still has `LLM_PROVIDER=stub`, or you edited a file other
than `.env` in the project folder.

**Check inside the app** (after the command passes):

1. http://localhost:8000/api/v1/health shows `"llm_provider": "gemini"` (if it still says `stub`,
   restart the backend).
2. In Chat, ask a general question such as "Explain recursion with an example". With the AI on,
   you get a real explanation. Offline answers start with `[stub AI]`.
3. Open **Why this answer?** under a reply: for messages no rule recognises, *Decided by* shows
   **AI router**.
4. Exams → New exam: the questions are varied (multiple choice, true/false, …), not just
   fill-in-the-blank sentences copied from your file.

**If something goes wrong**

| You see | Meaning | Fix |
|---|---|---|
| `GEMINI_API_KEY is not set in .env` | key line is empty or `.env` is not in the repo root | check the file name is exactly `.env` (not `.env.txt`) and it sits next to `README.md` |
| `Gemini error 400` / `403` | key is wrong or disabled | copy the key again, no spaces or quotes |
| `Gemini error 429` | free-tier limit reached (requests per minute/day) | wait a minute, or try again tomorrow |
| `Gemini error 404: … no longer available to new users` | Google closed that model to new keys (embeddings may still PASS) | change `GEMINI_CHAT_MODEL` in `.env` to the model the message suggests, or `gemini-3.5-flash`; restart the backend |
| `Gemini error 503: … high demand` | Google is overloaded right now | wait a minute and try again, or use another Flash model |
| Chat says "The AI service is not available right now" | any AI failure; the app falls back safely | run `python -m src.ai.check` to see which part fails |
| `Gemini unreachable: ConnectTimeout` / `ConnectError` | no internet, or a network that blocks Google | check your connection; try another network |
| Only `Images` fails with error 400 | the chat model cannot read images | set `GEMINI_CHAT_MODEL` to a current Flash model in `.env` |

To go back to offline mode, set `LLM_PROVIDER=stub` and restart.

## Turning on the Claude smart tier (optional)

**What it does.** Some steps need a stronger model than the free providers: building a lesson or
unit plan, checking a student's solution, grading an essay, and rewriting an answer after a failed
check. With the smart tier on, those steps go to Claude. Everything else (explanations, examples,
summaries, rewording) stays on the free providers from the section above. If Claude fails, or the
token cap is reached, the free providers take over. The answer then lists `tier_fallback` under
checks passed in **Why this answer?**, so you can see it happened.

It is optional and paid. The app works without it; turn it on only when you test the lesson, essay
or solution features, or demo them.

**Step 1: create an Anthropic API key**
1. Go to the Anthropic Console (https://console.anthropic.com) and sign in.
2. Open **API keys** and click **Create key**. Copy it once; the console does not show it again.
   Anthropic API use is billed per token, so the account usually needs credit before calls work.

**Step 2: put the lines in `.env`**

Open `.env` in the repo root and uncomment the Claude lines at the end of the file (they are
commented out in `.env.example`), then fill in the key:

```
HARD_LLM_PROVIDER=anthropic
HARD_LLM_API_KEY=sk-ant-...paste-your-key-here
HARD_LLM_TOKEN_CAP=200000
```

Leave `HARD_LLM_MODEL` and `HARD_LLM_BASE_URL` out (or empty): the defaults in
`src/core/config.py` are used. An empty `KEY=` line for these settings means "use the default".

**Step 3: set a token cap**

`HARD_LLM_TOKEN_CAP` is the most tokens (input plus output of all Claude calls) the smart tier may
spend. The counter starts at zero each time the backend starts. When it is used up, the free
providers answer. `0` means no cap; do not use `0` while you test. 200000 is a small test budget.

**Step 4: restart the backend**

Settings are read only at start-up: stop `uvicorn` (Ctrl+C) and start it again.

**Step 5: check that it works**

`python -m src.ai.check` tests the free providers only; it does not test the smart tier. Check it
this way instead:
- Ask Chat for a lesson plan on one of your files or a topic. Watch the backend terminal: a line
  `AI provider hard-tier failed (...)` means Claude did not answer, and the reason is in brackets.
- No such line and no `tier_fallback` under **Why this answer?** means Claude answered.

**Cost and keeping the key private**
- Each Claude call costs money. Keep the cap low while you test, and watch the usage on the
  Anthropic Console.
- Never paste the key into a chat, a commit, a screenshot or a shared file. `.env` is listed in
  `.gitignore`, so git does not upload it, but it is still your secret.
- If a key leaks, delete it in the Anthropic Console and create a new one.

**If something goes wrong**

| You see | Meaning | Fix |
|---|---|---|
| `hard-tier failed` with an authentication or 401 reason | the key is wrong, copied with a space, or deleted | copy the key again into `HARD_LLM_API_KEY` (no quotes); restart the backend. Until then the free providers answer |
| `tier_fallback` in **Why this answer?**, no error line | the token cap is used up | raise `HARD_LLM_TOKEN_CAP`, or restart the backend to reset the counter; `0` removes the cap |
| `hard-tier failed` with a 404 or "model" reason | the model name is not available to your key | remove the `HARD_LLM_MODEL` line, or set a current model name from Anthropic's models overview; restart |
| The backend does not start, with a validation error about `HARD_LLM_TOKEN_CAP` | the value is not a whole number (an empty line is fine: it uses the default) | write a whole number (`0` for no cap) or delete the line |

To go back to free providers only, comment out `HARD_LLM_API_KEY` and restart the backend.

## Running the routing benchmark (for evaluation, optional)

**Do I need this?** Only if you work on the chat routing, prompts or evaluation (lead, member 5).
The course requires measured evidence (R8), and this is how we produce it.

The benchmark sends 75 test messages (`eval/cases/routing.jsonl`, 40 Vietnamese, 35 English) to the
router and checks each one went to the right place (planner, retrieval, web, explain, general,
quiz, exam, clarify or decline). It prints the accuracy and the misses and saves a result file in
`eval/results/`.

```bash
python -m eval.run_eval --label gemini      # --label is any short name for this run
```

- With `LLM_PROVIDER=stub`, only the fixed rules route messages. The latest saved run scored
  **0.853** (`eval/results/routing-20261126-0922-stub-after-review-fixes.json`); its misses are
  messages that only the AI router can place.
- With `LLM_PROVIDER=gemini`, messages that no rule matches are routed by Gemini, so the off-topic
  and vague cases should improve.

The two result files side by side are the "before/after" comparison for the report: commit the new
file and write both numbers in [LOGBOOK.md](LOGBOOK.md). Details:
[docs/evaluation.md](docs/evaluation.md).

## Test accounts (optional)

Guest accounts were removed in v2 (D24). Create an account, or use `python run.py --demo`.

- **Password reset** without a mail server: the reset link is printed in the backend terminal.

Two more benchmarks work the same way: `python -m eval.run_retrieval` (finding the right page in
`eval/corpus/`, hit@3 and MRR) and `python -m eval.run_redteam` (injection and cheating attempts,
false positives). Results go to `eval/results/`; see docs/evaluation.md.

## Everyday commands

| What | Command |
|---|---|
| Backend tests | `pytest` |
| Backend lint / format | `ruff check .` · `ruff format .` |
| Routing benchmark (optional, see above) | `python -m eval.run_eval --label <name>` |
| Frontend build | `cd frontend && npm run build` (check `public/studio/api.js` with `node --check`) |
| Regenerate the API description after a backend change | `python -m src.export_openapi --out docs/openapi.json` |
| Reset local database (after a schema change) | stop the backend, delete `data/studymate.db` |

For the end-to-end visual suite (`frontend/e2e/visual.mjs`, lead and frontend team), the backend
must allow the Vite origin of that run: start it with `FRONTEND_ORIGIN` set to that origin (for
example `http://localhost:5181`), or the chat POST is refused by the CSRF check.

## Documentation

| Doc | What's in it |
|---|---|
| [StudyMate_Install_and_Run_Demo.pdf](StudyMate_Install_and_Run_Demo.pdf) | Install and start the demo, step by step, for everyone |
| [StudyMate_How_to_Use.pdf](StudyMate_How_to_Use.pdf) | Picture guide to every screen |
| [docs/engineering-rules.md](docs/engineering-rules.md) | Rules for everyone: structure, schemas, backend, AI use, workflow |
| [docs/old-v1/use-cases-old-v1.md](docs/old-v1/use-cases-old-v1.md) | All 102 use cases with IDs, priority, owner, acceptance rules, and the build status of each |
| [docs/api.md](docs/api.md) | Every endpoint, error codes, action cards |
| [docs/old-v1/architecture-old-v1.md](docs/old-v1/architecture-old-v1.md) | Pipeline, components, failure handling, retrieval |
| [docs/planner.md](docs/planner.md) | Exact deterministic planning algorithm + invariants |
| [docs/database.md](docs/database.md) | Tables and database rules |
| [docs/ai-integration.md](docs/ai-integration.md) | Where AI is used, provider, prompts, privacy |
| [docs/old-v1/frontend-design-old-v1.md](docs/old-v1/frontend-design-old-v1.md) | Design tokens, shell, motion |
| [docs/evaluation.md](docs/evaluation.md) | Benchmarks, metrics, error taxonomy, improvement cycle |
| [docs/schema-changelog.md](docs/schema-changelog.md) | Every schema change and why |
| [docs/decisions/](docs/decisions/) | Architecture decision records |
| [LOGBOOK.md](LOGBOOK.md) | Who did what, when, with which AI tool; weekly summaries and allocations |

## Team

Roles confirmed by the lead on 2026-11-20; members 3 and 5 named on 2026-11-26. Status as of
those dates; per use case see
[docs/old-v1/use-cases-old-v1.md › Build status](docs/old-v1/use-cases-old-v1.md#build-status), per session see
[LOGBOOK.md](LOGBOOK.md).

| Role | Name | Areas | Built so far |
|---|---|---|---|
| Lead | Khôi | Account/auth, chat + routing, orchestrator, reviews schemas | Scaffold, rules and schemas; the first working version of every area, backend and frontend; benchmarks (routing, retrieval, red team); ADRs 0001–0006; diagrams; ideas backlog (LOGBOOK rows 1–11, 13–16) |
| Member 2 | Phong | Dashboard, Schedule (planner), Progress | Busy/class painting with free as default; planner rest windows, class buffers, study window, two-pass fill; add/delete, drag, swap, resize and ripple-shift sessions; replan prompts; 24/12-hour time; plan preview calendar (SCH-01–10, SET-02, SET-03, DSH-02, DSH-03; rows 17–41) |
| Member 3 | Quan | Library, parsing, indexing, search | PR #46: delete several files at once, "needs review" reminder for files not opened in 7 days, editable cheat sheet of formulas and terms with AI tags on upload, links from exam questions to lecture pages; shared library removed on the lead's decision (LIB-04, LIB-05, LIB-08, EXM-21, LIB-11; row 104) |
| Member 4 | Khoa | Exams: generation, taking, grading | Lost-answer fix; practice → verified → real exam; report and fix; sure/guess; weak-topic exam; essays with rubric and photo answers; rule-first grading; readiness; coins, streak, shop and penguin mascot (EXM-06, EXM-09, EXM-16–25, PRG-05–08; rows 12, 42–45) |
| Member 5 | Hà | App shell, shared UI, Settings, Notifications, evaluation | Manual chat tests (TEST_AI, TEST_AI_2, TEST_AI_3) behind Khoa's chat fixes and 9 routing benchmark cases; worked with Khoa in the Fifth week (rows 85, 86, 106) |
