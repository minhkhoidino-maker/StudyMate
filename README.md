# StudyMate

A study assistant for school and university students. It turns course files, deadlines and free time
into a study plan, practice exams and lessons, and uses the student's answers to improve the plan.
CSC10014 Computational Thinking, HCMUS 2026, track A: Intelligent Study Companion.

**New to this? Follow [StudyMate_Install_and_Run_Demo.pdf](StudyMate_Install_and_Run_Demo.pdf)**: every step
with pictures, no programming knowledge needed.

**Picture guide: [StudyMate_How_to_Use.pdf](StudyMate_How_to_Use.pdf)** ·
Report: [StudyMate_Source_and_Demo_Report.pdf](StudyMate_Source_and_Demo_Report.pdf)

## Start

You need [Python](https://www.python.org/downloads/) 3.12 or newer and [Node.js](https://nodejs.org)
22.12 or newer (20.19+ also works). Open a terminal in this folder.

**See the working demo** (a made-up student with Books, a plan and exams; no AI key needed):

```
python run.py --demo
```

Sign in with `demo@example.com` and password `studymate-demo`.

**Start with your own empty copy:**

```
python run.py
```

The first start installs everything and takes a few minutes. Then the page opens at
<http://localhost:5173>. Press Ctrl+C in the terminal to stop. On macOS and Linux write `python3`.
The page needs internet access for its fonts, styles and formulas.

<details><summary>The same steps by hand</summary>

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
npm --prefix frontend ci
```

Then, in two terminals (on macOS / Linux use `.venv/bin/python` and `cp`):

```powershell
.venv\Scripts\python -m uvicorn src.main:app
```

```powershell
npm --prefix frontend run dev
```

</details>

## AI (optional)

Without a key you can use Courses, Books, the Whiteboard, planning, prepared exams and progress.
Writing exams, splitting a file into cards, AI lectures, new quiz questions and the Butler need a
key. Put one in `.env`, for example:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

Restart the app. Check the key with `.venv\Scripts\python -m src.ai.check`. Never share `.env`.

## Test

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m eval.v2.a01_measure
```

Tests use a temporary database, no network and no key. More benchmarks: [eval/v2/README.md](eval/v2/README.md).

## Folders

| Folder | Contents |
|---|---|
| `src/` | Backend (FastAPI), one folder per capability |
| `frontend/` | Web page and its API adapter |
| `demo/` | Demo account, its content, and two sample lessons to upload |
| `tests/`, `eval/` | Automated tests; benchmarks with their cases and results |
| `docs/` | [api.md](docs/api.md): every address and error code of the backend. A test compares it with the code |
| `alembic/` | Database migrations |

| File | Purpose |
|---|---|
| `run.py` | Installs and starts everything |
| `.env.example` | Sample configuration, no real keys |
| `requirements.txt`, `frontend/package-lock.json` | Backend and frontend dependencies |
| `requirements-ocr.txt` | Optional: read text in pictures on this computer (large download) |

## Problems

| You see | Do this |
|---|---|
| `python` or `npm` is not recognised | Install it, then open a new terminal |
| "Port 8000 is already in use" | Close the other copy of StudyMate |
| "Cannot reach the server" | Read the error in the terminal and start again |
| An AI button does not work | Check the key with `src.ai.check`, then restart |
| You want a fresh demo | Stop the app, delete `data/demo.db`, start the demo again |
