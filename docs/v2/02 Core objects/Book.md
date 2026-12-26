---
tags: [plan, core-object, Q1, Q4]
---
# Book

> [!quote]- Your original draft text (kept as you wrote it)
> Book is the study place for student to create references for study purposes. This will replace the library module in the project with a more creative ways to learn instead of just throw file onto its.
> - When not open(UI at main page): Book act as an description paper of different information like date created, deadline, number of assets,...
> - When open: its become a full screen window for user to create asset inside.
>
> Feature when open:
> - Create new assets
> - create link between asset exp: arrow, ...
> - organize button: organize the messy workplace(use algorithms or AI)
> - refine assets by AI (feature for AI)
>
> Book can be create by Algorithms or AI:
> - A subject/knowledge that the user having no resources/references can be generate by using AI to search for information and create asset relate to it
> - A file(.pdf, docx, excel, md, ...) can be turn into a book using algorithms alone or with AI help
> - A image can be turn into a book using OCR + algorithms or solely by AI.

## What a Book is
A Book is the student's study place for **one subject's lesson content** ([[Draft mind map (transcription)]]). The student builds it from [[Asset]]s on a visible whiteboard. It **replaces the Library**: instead of throwing files into folders, files become Books and assets ([[Removed features]]).

- A **Book belongs to a Course**; a Course can have many Books; tasks and exams stay under the Course.
- A Book with no fitting Course goes into a default **"Unsorted" Course**; the user can move it later.

## Closed Book = a card (Dashboard)
Shown as a card on the **Dashboard** and in the Course page's **Books tab** (which replaces the Files tab) ([[Q4 Workplace]]). The card is a "description paper":

| Detail | Source |
|---|---|
| Name, description | the user |
| **Date created** (the "time" in [[Q1 Information]]) | automatic |
| Deadline (optional) | the user |
| Status: in progress / **done** / **late** | done button or deadline |
| Number of assets | automatic |
| Estimated study time left | [[A01 Asset measurement]] (decided on the answer sheet) |
| Stars earned in the Book | [[A15 Star rewards]] (decided on the answer sheet) |
| Linked tasks (count) | [[A06 Task understanding]] (decided on the answer sheet) |
| % of assets studied | lessons/assets marked done (decided on the answer sheet) |
| Scheduled or not | the Book's schedule choice (decided on the answer sheet) |
| Member avatars | only when the Book is shared (decided on the answer sheet) |

## Open Book = full-screen whiteboard
| Feature | How it works | Algorithm |
|---|---|---|
| Create new assets | any format from [[Asset]] | — |
| Link assets | arrows, with an **optional label** ("causes", "example of") set by the user or an algorithm | [[A02 Organize and connect]] |
| **Organize** button | tidies the messy board; **applied at once, with Undo**; algorithm first, AI checks, AI may only reposition | [[A02 Organize and connect]], [[A17 AI referee]] |
| Refine assets by AI | AI improves content; protected assets are refined as a **copy** | [[Lecture]], [[AI usage (API key)]] |
| **Create lecture** button | builds a lecture path from the Book | [[A12 Lecture pattern]] |
| **Graph view** toggle | Obsidian-style graph of how the Book's assets connect | [[A02 Organize and connect]] |

Mind-map note: the whiteboard is where the user "adds assets themselves; assets can be connected when their knowledge is related; rearrange; systematize the overall knowledge". AI's job there: refine knowledge in assets, connect assets → show relationships.

## Deadline, done, late and the flag
- **Deadline option** when creating a Book. The user marks it done with a **button**.
- Done or deadline passed → the Book **stays**, shows **done** or **late**, and **stays editable**.
- **Flag = the Book's finish line**: at done/late, the flag totals the Book's stars for the user ([[Star]], [[A15 Star rewards]]). **Late has no effect on stars.**

## How a Book is created
| Way | What happens | Algorithm |
|---|---|---|
| By hand | empty Book, the user adds assets | — |
| **From a file** (PDF, DOCX, PPTX, XLSX, MD, …) | the user chooses **new Book** / **asset in a chosen Book** / **merge into one existing asset**; the file is cut into assets of the right format; algorithms alone or with AI help | [[A13 File to Book conversion]] |
| **From an image** | OCR + algorithms first; AI only when OCR gives up; **no "solely by AI" option** (replaces the last line of your original text) | [[A03 OCR and image understanding]] |
| **No file** (subject with no material) | AI searches the web and writes a course → **new Book, one asset per chapter** | [[A13 File to Book conversion]], existing `src/orchestrator/course.py` |

## Scheduling and tasks
- **The user chooses whether a Book is scheduled**: asked at creation ("Add to schedule?"), changeable later on the Book page. Personal-project Books can stay unscheduled. A chosen Book is planned by [[A05 Scheduling]]; a chosen Book without a deadline fills free time after work with deadlines; **a Book with no asset is not scheduled**.
- Lectures in a Book are scheduled automatically, with a switch to stop any time ([[Lecture]]).
- Tasks are linked to Books by [[A06 Task understanding]] ([[Task and Book link]]).

## Courses (decided 2026-12-10)
- Courses keep today's features (add, rename, archive, colour, credits) and now hold Books, tasks and exams.
- **Importing the class timetable also creates the Courses** it names (today it only creates class times).
- **Archived Course**: its Books are **hidden** (still readable in the archive) and **not scheduled** — the same as its tasks today.
- The **"Unsorted" Course** works like any other: its Books can be scheduled.
- **Own data**: students can **export** their data — now including Books and assets — and **delete their account** (extends today's ACC-10).

## Whiteboard and source files (decided 2026-12-10)
- Arrows suggested by the algorithm are **added directly**; the user can delete them ([[A02 Organize and connect]]).
- When a file becomes a Book, the **original file stays attached** to the Book (downloadable, and needed for citations to its pages).

## Deleting, versions and sharing (decided 2026-12-10)
- **Trash**: a deleted Book goes to a **trash for 30 days** and can be restored; after that it is gone for good.
- **Version history**: every change to an asset (by the user, AI or the butler) saves a version that can be restored; versions are **kept for 30 days** ([[Asset]]).
- **Sharing — edit together**: a Book can be shared with classmates.
  - **Roles**: **owner** (invites, changes sharing, deletes), **editors** (edit), **viewers** (read and study). If the owner **deletes their account or leaves**, ownership **passes to the longest-standing editor**.
  - **Each member separately**: every member chooses whether to schedule it, earns their own stars, and has their own progress and weak points.
  - **Live co-editing**: everyone sees the others' changes at the same time (like Google Docs); when two members change the same asset at once, the changes are **merged live**.
  - **Stars for creating an asset** go **only to the member who created it**.
  - **AI use** (refine, lecture, butler) uses **the asking member's own quota/key**.
  - A **lecture** from a shared Book can be **personal or shared** (the member chooses).

> [!note] For the executing Claude
> Live co-editing and live merging are a large new system piece (real-time sync and merge, e.g. a CRDT or operational-transform approach). Today StudyMate has no real-time collaboration; propose the approach, benchmark it, and ask before building. Sharing adds a member table (Book, user, role) and changes every "is this the user's Book?" check (today `get_owned_*` style checks in the routers).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **Both steps are a must** (decided 2026-12-11, [[Decisions 2026-12-11]] D13; nothing waits).
> **Live co-editing is built in two steps**, to fit the timeline:
> 1. **Soft lock per asset**: one member edits an asset at a time; the others see the changes appear at once (WebSocket push).
> 2. **Live merge (CRDT)**: Yjs in the frontend + `pycrdt-websocket` in the backend, first only for **Text box** assets.
> Both are new dependencies (`AGENTS.md` §2): write the reason in the PR and the LOGBOOK, and see [[Conflicts with current code]] (no background workers today, ADR 0005).

## Data a Book stores (proposal for the executing Claude)
| Field | Type | Notes |
|---|---|---|
| `id`, `user_id`, `course_id` | ids | `course_id` → "Unsorted" Course when none fits |
| `name`, `description` | text | |
| `created_at` | datetime | shown on the card |
| `deadline` | datetime, optional | |
| `status` | `active` / `done` / `late` | |
| `finished_at` | datetime, optional | when the flag closed it |
| `stars_total` | number | filled by the flag ([[A15 Star rewards]]) |
| `source` | `manual` / `file` / `image` / `web_course` | |
| `board` | positions of assets, arrows (from, to, label, by user/algorithm), clusters | [[A02 Organize and connect]] |

## Algorithms used
[[A01 Asset measurement]] · [[A02 Organize and connect]] · [[A03 OCR and image understanding]] · [[A05 Scheduling]] · [[A06 Task understanding]] · [[A12 Lecture pattern]] · [[A13 File to Book conversion]] · [[A15 Star rewards]] · [[A17 AI referee]]
