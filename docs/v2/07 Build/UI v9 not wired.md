# UI v9: what is not wired yet

ADR 0022: v9 (`frontend/index.html`) is kept as the design team made it. When signed in, the
parts below either show "Chưa hỗ trợ" / "Not supported yet", stay local to the browser, or
still show the design file's sample text. Wired parts are listed at the end.

Checked in the browser on 2026-12-12 with a test account on `data/preview-v9.db` (stub AI).

## Not supported yet (button shows "Chưa hỗ trợ")

| Page | What | Why / what is needed |
|---|---|---|
| Lecture | Create Lecture, the whole Lecture page and its Quiz game panel | v9's lecture shape (units, lessons, unit quiz, cram drill, mini quiz) is not mapped to `/lectures`, `/lessons/{id}`, `/units/{id}/quiz`, `/quiz…` yet. Helpers for the quiz game exist in `api.js` (`quizStart`, `quizAnswer`, `quizNext`, `quizLeave`). The React v7 Lecture page still works at `/v7.html` |
| Add material | "No file (AI course)" tab; Special file: image (OCR), code, Excel | Needs `/books/from-course`, image upload to an Image asset, `/books/{id}/assets/import-csv`. Video link and "Has a file" work |
| Whiteboard | Refine by AI, AI add note | The server has no "refine a copy" or "add a note" call yet |
| Whiteboard | Download source file | Needs the Book's kept file id on the card |
| Schedule | Import timetable (demo modal) | Needs a paste/CSV step to `POST /timetable` |

## Local only (works in the browser, not saved)

| Page | What |
|---|---|
| Schedule | Rest-day toggle, focus timer, calendar view choice |
| Schedule | Moving an exam block on the calendar (an exam is a task deadline, not a session) |
| Butler | Learner level and Answer/Learn switch, message thumbs up/down, attachments |
| Account | Mood and window height |
| Dashboard | Shelf positions (per device, like ADR 0021) |

## Still showing the design file's sample text

| Page | What |
|---|---|
| Progress | The "Show detailed" boxes under Questions / Assets / Hours, the study-habit line, the course gains (before = after = readiness) |
| Whiteboard | "Minh (Editor) editing…" presence badge, "Source_Notes.pdf" button label, version list (only the current version) |
| Exams | Source passage in "Open source excerpt"; history lists only this visit's exams |

## Missing in v9

- No sign-out button (the adapter has `SMApi.signOut()`); no dark mode; no way to edit profile
  fields (name, school year, weekly target) from Account.

## Not checked

- Butler plans: confirm in own words → step-by-step run → undo. Written against `/butler`,
  `/butler/plans/{id}/step|undo` and `/butler/actions`, but the stub AI cannot make plans.
- Shared Books with two accounts, live co-editing (the v9 file has no Yjs client).

## Wired (signed in)

Sign-in / sign-up · Dashboard shelf, widgets, ticker numbers · Add material from a file (new
Book, into a Book, merge) and from a video link · Courses: create (timetable form), archive,
colour, tasks (add, done, link) · Book spread: schedule on/off, mark done · Whiteboard: create,
edit (all 7 formats), rate, protect, schedule, drag, arrows, trash and restore, copy to another
Book, restore a trashed Book, accept an AI note, invite by email · Schedule: Today missions
(done, partial, missed, undo), week calendar from real sessions and exams, drag to move,
"study today" · Exams: build from Books / Course / assets, take, submit, server grading, stars,
mistake flashcards, felt level, report a question · Progress: stars, streak days, hours,
questions, accuracy, assets, done/left, weak and strong topics, flagged Books, plan-kept rate ·
Butler: answers with sources · Bell: read, mark all read · Account: language, AI switch, own AI
key, export zip, delete account.

Tried in the browser against the server: sign-in, shelf, upload a file as a new Book, new
Course from the timetable form, archive, Text edit, rating, new asset, auto arrow, drag, trash
and restore an asset, copy an asset to another Book, mission done (+stars), calendar move
(refused into the past, saved for a later hour), exam build → submit → grading, Progress tabs,
Butler answer, mark a notification read, language switch. Written but not clicked yet: colour,
partial / missed / undo, restore a trashed Book, accept an AI note, invite, own AI key, delete
account.
