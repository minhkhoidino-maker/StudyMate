# UI v9: what is not wired yet

ADR 0022: v9 (`frontend/index.html`) is kept as the design team made it. When signed in, the
parts below either show "Chưa hỗ trợ" / "Not supported yet", stay local to the browser, or
still show the design file's sample text. Wired parts are listed at the end.

Checked in the browser on 2026-12-12 with a test account on `data/preview-v9.db` (stub AI).

## Not supported yet (button shows "Chưa hỗ trợ")

| Page | What | Why / what is needed |
|---|---|---|
| Lecture | Personal / Shared pill on an existing lecture | `LectureUpdate` has no `scope`: the scope is chosen only when the lecture is made |
| Lecture | Cram: "Schedule Cram Session" | No call for it; the planner adds cram sessions by itself before an exam |
| Whiteboard | Refine by AI, AI add note | The server has no "refine a copy" or "add a note" call yet |

## Local only (works in the browser, not saved)

| Page | What |
|---|---|
| Schedule | Focus timer, calendar view choice (rest days are saved since v2-UI28) |
| Schedule | Moving an exam block on the calendar (an exam is a task deadline, not a session) |
| Butler | Learner level and Answer/Learn switch, message thumbs up/down, attachments |
| Account | Mood and window height |
| Dashboard | Shelf positions (per device, like ADR 0021) |
| Lecture | "Dismiss" on the rebuild notice (per device); "Remove" on an AI note in the lesson (the note stays on the asset and comes back after a reload) |
| Lecture | Guided: "I solved it" / "Still stuck" (no server record, so no stars and no weak topic) |
| Bell | "Mark unread" and "Delete" on a notification (added by the m3 UI/UX merge, 2026-12-13): the adapter calls `POST /notifications/{id}/unread` and `DELETE /notifications/{id}`, which the server does not have yet, so it keeps them in localStorage. "Mark read" is saved (`read = true`); the server deletes a notification only after 30 days (NTF-03) |

## Still showing the design file's sample text

| Page | What |
|---|---|
| Progress | The "Show detailed" boxes under Questions / Assets / Hours, the study-habit line, the course gains (before = after = readiness) |
| Whiteboard | "Minh (Editor) editing…" presence badge, version list (only the current version) |
| Exams | Source passage in "Open source excerpt"; history lists only this visit's exams |

## Limits of the Lecture wiring

- v9's unit quiz, cram drill and quiz game only have choice buttons. Fill-in questions are left
  out of the unit quiz and cram drill. The server still counts them, so after "Grade Quiz" the
  toast shows both: the choice score and the saved score with how many fill-ins were left out.
  In the quiz game a fill-in question can only be skipped.
- "This lecture" in the quiz game plays one Book when the lecture has one Book, else all Books
  (the quiz game has no "these Books" mode).
- Opening the Lecture page starts a quiz game session on the server. Going to another page or
  closing the tab closes it (`/quiz/sessions/{id}/leave`), so its answers are kept.
- Opening Guided makes the unit quiz of the open unit (it is the source of the problem).

## Missing in v9

- No sign-out button (the adapter has `SMApi.signOut()`); no dark mode; no way to edit profile
  fields (name, school year, weekly target) from Account.

## Not checked

- Butler plans: confirm in own words → step-by-step run → undo. Written against `/butler`,
  `/butler/plans/{id}/step|undo` and `/butler/actions`, but the stub AI cannot make plans.
- "No file (AI course)": asks the Butler for a web course, then saves its `course_save` card with
  `/books/from-course`. Needs the real AI and web search; with the stub it shows "could not write
  a course now".
- Shared Books with two accounts, live co-editing (the v9 file has no Yjs client).

## Wired (signed in)

Added on 2026-12-12 evening (UI19): Schedule "Import timetable" (pick a CSV: weekday, start, end,
course, room → `POST /timetable`; tried: 2 slots and 1 new Course), whiteboard source-file button
(shows and downloads the Book's kept file; tried), AI course tab (see Not checked).
Special file (UI22): Image, Code and Excel open the browser's file picker when "Create" is
pressed (v9's form only names the file). Image and code go to `/books/upload`; Excel takes a
.csv and makes a flashcard asset with `/assets/import-csv` (a header row becomes a card). Tried
with a .png, a .py and a .csv.

Sign-in / sign-up · Dashboard shelf, widgets, ticker numbers · Add material from a file (new
Book, into a Book, merge) and from a video link · Courses: create (timetable form), archive,
colour, tasks (add, done, link) · Book spread: schedule on/off, mark done · Whiteboard: create,
edit (all 7 formats), rate, protect, schedule, drag, arrows, trash and restore, copy to another
Book, restore a trashed Book, accept an AI note, invite by email · Schedule: Today missions
(done, partial, missed, undo), week calendar from real sessions, exams, classes and busy
times, drag to move, "study today", rest days and planner settings, "+ Create" (class, busy
time, study session), "Make plan", delete a slot or session · Courses: delete a course, delete
a Book from its card (Undo) · browser Back between pages · Exams: build from Books / Course / assets, take, submit, server grading, stars,
mistake flashcards, felt level, report a question · Progress: stars, streak days, hours,
questions, accuracy, assets, done/left, weak and strong topics, flagged Books, plan-kept rate ·
Butler: answers with sources · Bell: read, mark all read · Account: language, AI switch, own AI
key, export zip, delete account · Lecture: create from Books, units and lessons read from the
assets, mark lesson done / undo (stars), "Explain this spot" (AI note in the asset's AI column),
unit quiz (server grading), cram drill (graded per question, then submitted), guided solving
(hint, partial step, full solution from the server), schedule switch, rebuild notice, quiz game
panel (answer, skip, next, save / reset / pool).

Tried in the browser against the server: sign-in, shelf, upload a file as a new Book, new
Course from the timetable form, archive, Text edit, rating, new asset, auto arrow, drag, trash
and restore an asset, copy an asset to another Book, mission done (+stars), calendar move
(refused into the past, saved for a later hour), exam build → submit → grading, Progress tabs,
Butler answer, mark a notification read, language switch; Lecture: create from two Books, read
a lesson, mark done (saved), explain a paragraph (note kept after reload), unit quiz graded and
submitted, cram drill to the end (attempt submitted), guided steps 1–3, quiz game answer / skip /
next / save (record on `/quiz/records`). Written but not clicked yet: colour,
partial / missed / undo, restore a trashed Book, accept an AI note, invite, own AI key, delete
account.
