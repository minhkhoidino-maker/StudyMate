# StudyMate

A study assistant for school and university students. It turns course files, deadlines and free time
into a study plan, practice exams and lessons, and uses the student's answers to improve the plan.
CSC10014 Computational Thinking, HCMUS 2026, track A: Intelligent Study Companion.

Full guide with pictures: [docs/StudyMate_How_to_Use.pdf](docs/StudyMate_How_to_Use.pdf).

## Install (once)

You need Python 3.12 or newer and Node.js 20 or newer. Run these in the project folder.

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
npm --prefix frontend ci
```

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
npm --prefix frontend ci
```

## Run (every time)

Use two terminals, both in the project folder. On macOS / Linux write `.venv/bin/python`.

```powershell
.venv\Scripts\python -m uvicorn src.main:app
```

```powershell
npm --prefix frontend run dev
```

Open <http://localhost:5173>. Press Ctrl+C in each terminal to stop.
The interactive API reference is at <http://localhost:8000/docs>.

## Demo account (optional)

With the backend running:

```powershell
.venv\Scripts\python demo\seed_demo.py
```

It prints the email and password of a made-up student with two Courses and two deadlines.
`demo/cay-nhi-phan.md` is a sample lesson to upload.

## AI (optional)

Without a key, Courses, Books, the Whiteboard, planning, lectures from existing cards and progress work.
Writing exams, splitting a file into cards, new quiz questions and the Butler need one. Put a key in `.env`, for example:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

Restart the backend, then check it with `.venv\Scripts\python -m src.ai.check`. Use
`LLM_PROVIDER=stub` to stay fully offline. Never share `.env`.

## Test

```powershell
.venv\Scripts\python -m pytest
.venv\Scripts\python -m eval.v2.a01_measure
```

Tests use a temporary database and no network. More benchmarks: [eval/v2/README.md](eval/v2/README.md).

## Folders

| Folder | Contents |
|---|---|
| `src/` | Backend (FastAPI), one folder per capability |
| `frontend/` | Web interface and its API adapter |
| `alembic/` | Database migrations |
| `tests/`, `eval/` | Automated tests; benchmarks with cases and results |
| `demo/` | Demo account script and sample lesson |
| `docs/` | Architecture, API, database, algorithms, decisions, diagrams |

## Problems

| You see | Do this |
|---|---|
| `python` or `npm` not recognised | Install it, then open a new terminal |
| "Cannot reach the server" | Start the backend, or read the error in its terminal |
| Port 8000 or 5173 in use | Close the other copy of the app |
| An AI button does not work | Check the key with `src.ai.check` and restart the backend |
