---
tags: [build, ui, v2]
---

# UI prototype vs agreed decisions

The lead's rule (2026-12-12): build the frontend from `studymate_ui_prototype.html`; **where it
conflicts with what was agreed, follow what was agreed.** Each row says what the prototype shows,
what the app does instead, and why. ADR: [[0021-v2-ui-from-design-prototype]].

| # | Page | Prototype | App | Why |
|---|---|---|---|---|
| 1 | Bell | Settings: deadline rule warnings, auto-replan moves, lecture rebuilds, butler suggestions | The backend's settings: session reminders, deadline alerts, reminder lead time, email digest | Only these exist in `NotificationPreferences`; kept in the bell pop-up as decided (Q4) |
| 2 | Dashboard settings | No-AI switch in the page drawer | On the Account page only | Decided 2026-12-10: the No-AI switch is account-wide |
| 3 | Dashboard settings | Screen height, warm oat / golden hour, 3D parallax, auto-assign to Unsorted | Not ported; settings are card sort, widgets open, re-arrange shelf | Demo frame controls; Unsorted is automatic in the backend |
| 4 | Dashboard shelf | Books keep a bay and slot | Kept per device (localStorage), default grouped by Course | The API has no shelf position |
| 5 | Add material | "No file (AI course)": AI writes a course from a topic | "Paste a course": pasted course text → Book (`/books/from-course`) | The backend turns a web course into a Book; no topic-to-course generator was agreed |
| 6 | Add material | Video: chapters and key frames extracted | A Book with a Video asset holding the link | The Video asset stores a URL or file only |
| 7 | Import timetable | One form for one Course (code, name, credits, colour, next exam in N days) | Pasted CSV timetable → lesson hours + Courses (D18); the one-Course form is the second tab | D18; exams are tasks, so "next exam in N days" is not a Course field |
| 8 | Butler | Attach Books/assets, "Answer or learn?" toggle, demo quick prompts, thumbs | Not shown | The butler API takes text and the page only; answer-or-learn is decided by the pipeline |
| 9 | Whiteboard | Refine by AI rewrites the selected asset | Sends "refine this Book" to the butler | No refine endpoint; the butler runs it through its catalogue with confirmation (A20) |
| 10 | Whiteboard | "Minh (Editor) editing…" cursor | Real soft-lock badges from the live socket | WP18 |
| 11 | Whiteboard | Book's source PDF chip in the top bar | Not shown | A Book has no single source file in the API |
| 12 | Asset studio | "+ Gap" asks AI for a note | Not shown; AI notes appear and can be accepted | No endpoint for an on-demand gap note; Explain-this-spot lives in Lecture |
| 13 | Asset studio | Arrow label edited in place | Edit = delete + create | No PATCH for arrows |
| 14 | Lecture | Unit quiz and cram drill run inline in the lecture stage | They start an exam attempt on the Exams page | The backend returns them as exams (D26 moved them to Lecture as exams) |
| 15 | Lecture | Companion panel with Quiz game **and Notes** | Quiz game only | No notes API |
| 16 | Exams | Start exam begins the real exam | Starts a practice attempt | Backend rule: the real exam only asks questions verified in practice (`NOT_VERIFIED`) |
| 17 | Exams | "Worth up to N ★" computed in the page | Shown after the exam is built | The star value comes from A09 on the server |
| 18 | Exams | Handwritten photo answer (EXM-25) | Not wired yet | Time; the endpoint exists (`/attempts/{id}/photo`) |
| 19 | Progress | Fixed star ranges 0–25 / 26–50 / 51–100 / 100+ | The student's own milestones from `/progress/stars` | A04 milestones adapt to the student |
| 20 | Schedule | "Studio Master" badge, "Planner score x/100", "+5m log" | Today's star label, the session's own score, stop-and-log of real focused minutes | Values come from the backend (A04, A05, A22) |
| 21 | Account | Degree, academic year, preferred rhythm, "Claude AI active" | School year, study goal, weekly target hours, learner level; AI on/off from the No-AI switch | The fields `UserPublic` has |
| 22 | All | Light theme only | Light and a warm dark theme | the team rules: both themes must work |
