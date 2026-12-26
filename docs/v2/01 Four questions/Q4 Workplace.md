---
tags: [plan, Q4, ui]
---
# Q4. How to show the student a simple but beautiful workplace?

> [!warning] Two things you will give later — ask before any UI work
> - [ ] The **visual style** (you will describe it).
> - [ ] The **UI library** to use (you will name it). Today the frontend has no component library: custom components, `lucide-react` icons, `motion`.
> See [[Open questions]].

> [!info] Answer sheet (2026-12-10)
> Visual style and UI library **wait until the UI/UX design team finishes**; so do how a page's settings open and what replaces the mascot. Claude's proposals stay on record until then: warm orange/cream bookshelf style from the v3/v4 dashboard mock-ups; **React Flow** (`@xyflow/react`, MIT) for the whiteboard and graph view; settings in a panel that slides in from the right (bottom sheet on phones); a StudyMate wordmark + bookshelf illustration instead of the mascot.

## Screens
```mermaid
flowchart TD
    DB[Dashboard: Book cards, Daily progress] --> BW[Book: full-screen whiteboard]
    BW --> AS[Asset opened]
    BW --> GV[Graph view toggle]
    CO[Course page: Books / Tasks / Exams / Schedule tabs] --> BW
    DB --> SCH[Schedule]
    SCH --> ST[Today tab]
    SCH --> SC[Calendar tab]
    DB --> EX[Exams]
    DB --> QG[Quiz game]
    DB --> PR[Progress: Daily / Weekly]
    DB --> LEC[Lecture module: lectures, units, lessons]
    ALL[Every page] --> BUT[Butler chat box]
    BUT -- expand --> CH[Full chat page]
```

## Main page = Dashboard
Shows **Book cards**. A closed Book is a "description paper": date created, deadline, number of assets, done/late status, … ([[Book]]). Daily progress ([[Q3 Progress]]) also fits here (proposal).

### Dashboard extras kept (decided 2026-12-10)
Exam readiness per Course · mock exam hint (2–3 days before an exam) · deadline risk banner (now also showing the rule-breaking warnings of [[Scheduling algorithm]]) · weekly ring (hours done vs planned).

### Messages and languages (decided 2026-12-10)
- New system messages (rules broken, lecture updated, replan moved things, butler suggestions) go to the **notification bell**; the butler also mentions the important ones.
- The app stays in **Vietnamese and English**.

## Course page
Tabs today: Files, Tasks, Exams, Schedule. **Files → Books** (a tab listing the Course's Books as cards).

## Schedule module: two tabs
- **Today**: missions (today's study sessions), tasks and Books due or worked on today, exams on today's lesson hours; mark done/partial/missed, start the focus timer, open the Book or task.
- **Calendar**: the full calendar (week / day / month). An exam on a lesson hour is drawn **on top of the class block**, and that lesson hour shows the **task type icon**.
Details: [[Scheduling algorithm#Two tabs in the Schedule module]].

## Inside a Book: the whiteboard
Source: mind map bottom part ([[Draft mind map (transcription)#3. Book, whiteboard and asset (bottom of the map)]]).
- Click a Book → a **full-screen whiteboard**.
- The user adds assets; related assets can be **connected** with arrows (**optional labels**); assets can be rearranged to systematize the knowledge.
- Buttons: create asset, link assets, **organize** (applied at once, with **Undo**), **refine by AI**, **create lecture** ([[Lecture]]), **graph view** toggle.
- Sketch in the draft: boxes joined by arrows, a small round button in the bottom-right corner.

## Inside an asset
- Click an asset → it opens; it holds documents (lecture, image, file, text, video) and formats (text box, quiz/Q&A, comparison, flash card, image, video, links) — full list in [[Asset]].
- Sketch in the draft: boxes for *text*, *@ link*, *image*, *video*, and a **column on the right edge where AI writes** if it wants to add something.

## Settings on every page
Decided by the lead (2026-12-10): **every page has its own settings button**; settings are **not kept in one overall Settings page**.

For reference, today's overall Settings page (`frontend/src/pages/settings/SettingsPage.tsx`) has these tabs: Profile · Study (planner preferences) · Notifications · Appearance & language · AI key & usage · Privacy. Courses are managed elsewhere (SET-01).

> [!check] Decided (2026-12-10)
> - The overall Settings page is **kept for account-wide things only**: profile, appearance & language, AI key & usage, privacy. Page-specific settings move to their pages (e.g. today's *Study* tab → Schedule page settings — proposal).
> - **Notification settings stay in one place** (where exactly — e.g. the notification bell or the account page — is a proposal for the executing Claude).
> - **What each page's settings contain**: decided on the answer sheet — see the callout under *Settings on every page*.
> - **How a page's settings open: decided together with your visual style** ([[Open questions]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **What each page's settings contain**
> - **Schedule**: study window, rest times, rest days, session length, max hours per day, class buffer, exam buffer day, spare-room share.
> - **Book**: schedule it or not, deadline, sharing, "AI may not edit" default (`protected`), automatic lecture scheduling.
> - **Exam**: default number of questions, question types, time limit.
> - **Quiz game**: default mode (all Books / one Book), timer on/off.
> - **Progress**: show/hide Weekly items.
> - **Dashboard**: how Book cards are sorted.
> - The **No-AI switch** is account-wide, so it lives on the account Settings page.
>
> **Notification settings** live in one place: a small gear **inside the notification bell's pop-up**.

## What leaves the screen
Penguin mascot, aquarium, coins, shop, Library page, chat Lesson tab ([[Removed features]]).

## For the executing Claude
- Follow [[AI instruction]]: "use a UI library to mimic and create new assets for the web by following instruction and UI description" — the library is still to be named.
- Each UI piece needs tests (your rule); the project already uses Vitest (`npm test`) and Playwright + axe visual/accessibility scripts in `frontend/e2e/`.
