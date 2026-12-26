---
tags: [plan, feature, Q2]
---
# Scheduling algorithm (Algorithm xếp lịch)

Source: mind map ([[Draft mind map (transcription)#1.4 Scheduling algorithm (Algorithm xếp lịch)]]) + your answers (2026-12-10). The detailed algorithm design is in [[A05 Scheduling]].

> [!important] Extend, do not rewrite
> You chose to **extend the current planner**: `src/planner/scheduler.py`, specified in `docs/planner.md`.
> Already in it (checked 2026-12-10): 15-min grid, sessions 30–120 min, 14-day horizon, automatic rest 11:00–13:00 and 17:00–19:00, 2-hour buffer around classes, free-time grid, earliest-deadline safety guard, shortfalls, replan preview. Changing a constant needs a LOGBOOK entry.

## What goes into the plan
| Input | From |
|---|---|
| Tasks (open and completed) | Tasks, [[Q3 Progress]] |
| Task ↔ Book links, effort | [[Task and Book link]], [[A06 Task understanding]] |
| Books with assets, deadlines | [[Book]] |
| How long / hard each asset is | [[Measurements]], [[A01 Asset measurement]] |
| Strengths and weaknesses | [[A08 Weak-point detection]] |
| Free time, classes, preferences, session history | existing planner data |

## All schedule rules (one table)
Every rule the planner follows, in one place (gathered 2026-12-10).

**Source**: *Code* = already in StudyMate's planner (checked in `src/planner/` and `docs/planner.md`) · *Draft* = your mind map / notes · *Answer* = decided in our talks · *Claude* = my proposal.
**Status**: *existing* · *decided* · *proposal* (needs your approval) · *open* (needs your decision).
**Kind**: *hard* = never broken · *soft* = preferred, may give way so a deadline is met.

### 1. When study can happen
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R1 | Sessions only in **free time**, never in class or busy time | Code | existing | hard |
| R2 | **Rest times** skipped (default 11:00–13:00 and 17:00–19:00, changeable in Settings) | Code | existing | soft — a session dragged by hand may still go there; breakable for a deadline |
| R3 | **Buffer around classes** skipped (default 2 h before and after, changeable) | Code | existing | soft — same as R2; breakable for a deadline |
| R4 | Only inside the **study window** (new accounts 08:00–22:00, changeable) | Code | existing | hard for the automatic plan |
| R5 | Until the free-time grid is saved, every day 06:00–23:59 counts as free | Code | existing | — |
| R6 | **Rest days** — weekly (e.g. every Sunday) and specific dates — get **no missions** | Answer | decided | hard, unless the user presses **"Study today"**; breakable for a deadline |
| R7 | **"Study today"** on a rest day pulls missions from the next days into today, then replans the other days | Answer | decided | — |
| R8 | Plans **14 days ahead**, never past the latest deadline | Code | existing | hard |

### 2. Session shape
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R9 | Every start and end on a **15-minute grid** | Code | existing | hard |
| R10 | Sessions **30–120 min** (the user's session length, default 60) | Code | existing | hard |
| R11 | **Max study hours per day** (default 4) | Code | existing | breakable for a deadline, up to a cap |
| R12 | **Must have breaks**: a break between sessions (default 10 min) | Draft + Code | existing | breakable for a deadline (shorter, never under the cap) |
| R13 | **No studying non-stop**: after 120 min of study in a row, a longer break (20 min) | Draft (numbers: Claude) | decided (answer sheet) | breakable for a deadline, up to a cap |
| R14 | Harder / more complex material in **shorter sessions** (never below 30 min) | Claude (for your `...`) | decided (answer sheet) | soft |

### 3. What gets planned, and in what order
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R15 | **Score** = priority × type × hours left ÷ hours to deadline; highest first (weights: priority low 1 / normal 1.5 / high 2; type exam 1.3, quiz 1.1, lab 1, assignment 1, self-study 0.8) | Code | existing | — |
| R16 | **Safety guard**: a task that would otherwise miss its deadline goes first | Code | existing | hard |
| R17 | **Nothing is planned after a task's deadline** | Code | existing | hard |
| R18 | **Optional tasks** are filled last (score × 0.1) | Code | existing | soft |
| R19 | Tasks of **archived Courses** are not planned | Code | existing | hard |
| R20 | **Books are planned** as well as tasks; a Book's time = time of its unfinished assets ([[A01 Asset measurement]]) | Draft + Answer | decided (how: proposal) | — |
| R21 | **A Book with no asset is not scheduled** | Draft | decided | hard |
| R21b | **Scheduling is chosen by the user**: only Books/assets the user chose are scheduled. The choice is **asked at creation** and can be changed later **on the Book / asset page**; **one asset can be scheduled on its own** (some Books are personal projects done in free time) | Answer | decided | hard |
| R21c | **Lectures are scheduled automatically**; the user can turn this off **any time** with a switch on the lecture/Book page | Answer | decided | — |
| R21d | **Automatic missions** — lectures, spaced-repetition review missions, weak-topic reviews, cram drills — are made **only for Books/assets the user chose to schedule**; a lecture spanning several Books is scheduled as a whole if **any** of them is chosen | Answer | decided | hard |
| R22 | A Book **linked to a task** is planned for that task (earlier deadline of the two; not counted twice) | Claude | decided (answer sheet) | — |
| R23 | A **Book without a deadline**: not planned unless the user chose it (R21b); if chosen, it fills the free time **after** all work that has a deadline | Answer | decided | soft |
| R24 | Tasks with empty hours get an effort from linked assets; otherwise the type default (exam 10, assignment 6, lab 4, quiz 3, self-study 2 h) | Code + Claude | default existing, link part decided (answer sheet) | — |

### 4. Mixing subjects
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R25 | **No same subject back to back**: two sessions of the same Course/Book never follow each other directly — **except two sessions of the same task**, which may sit together | Draft + Answer | decided | breakable for a deadline (the mildest one) |
| R26 | Same-**course** bonus (×1.15) and the regroup of same-course sessions are **removed**; the same-**task** bonus (×1.25) stays | Code + Answer | decided | — |

### 5. Exams and lesson hours
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R27 | **Exam buffer day**: keep the day(s) before an exam free (default 1, 0–3), only when the work fits without it | Code | existing | soft |
| R28 | **Exam on a lesson hour**: placed automatically on the class of the same Course that contains its deadline; the user can move or remove it | Answer | decided | — |
| R29 | Class time stays blocked for study; prep sessions are still planned **before** the exam; planning deadline = **start of that class** | Answer | decided | hard |
| R30 | Allowed task types on lesson hours: a list — **Exam** for now | Answer | decided | — |

### 6. Deadlines on rest days
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R31 | **Deadline on a rest day**: plan to finish by the last non-rest day before it | Answer | decided | soft |
| R32 | If that work is still not done, the deadline **stays on the rest day, with a warning** | Answer | decided | — |

### 7. Long-term planning and spare room
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R33 | **Long-term plan → clear deadlines**: big Books/tasks with far deadlines get in-between target dates | Draft (how: Claude) | decided; in-between targets every 25 % of the work (answer sheet) | soft |
| R34 | **Spare room (sơ cua)**: normal plans leave part of the free time empty as a **reserve**; it is the first thing used when a deadline gets tight (size: 20 %) | Draft + Answer | decided (answer sheet) | breakable for a deadline |
| R35 | **Deadline-risk coefficient (hệ số)**: how short of time a deadline is; decides **when** and **how much** to break rules (see group 10) | Draft + Answer | decided (formula: proposal) | — |
| R36 | **Follow the user's intent** when rules are broken: when told which rule was broken, the user can **refuse that one rule** ("not my Sunday") — the planner respects it and tries the next level; if the deadline still can't be met, a warning. A session the user **drags by hand** into a rest time or rest day stays there | Draft + answer sheet | decided (Claude's proposal, waiting for the lead's review) | soft rules give way to the user |

### 8. Changes during the day and week
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R37 | **Finished today early → more work added automatically** (next missions pulled forward) | Draft + Answer | decided | — |
| R38 | **Empty day** (not a rest day, no missions) → missions from the next days taken **automatically** | Answer | decided | — |
| R39 | **Weak topics → a review session** ([[A08 Weak-point detection]]); timing: before the next exam of that Course or within 3 days | Answer (timing: Claude) | decided (timing: answer sheet) | soft |
| R40 | **After 1 week, reschedule** from strengths/weaknesses (weak topics more time, strong less) | Draft (factors: Claude) | decided (factors set by the benchmark) | — |
| R41 | **Fixed sessions never move**: past, done, partial, missed or locked | Code | existing | hard |
| R42 | Moving/resizing a session or adding a busy slot **pushes later sessions** to the next valid time that day | Code | existing | — |
| R43 | A dragged session is refused if outside free time, overlapping, or after the deadline (with the reason) | Code | existing | hard |
| R44 | **All replans are automatic** (new task, edited free time, missed session, priority change, …) and **start from tomorrow**; today changes only to save a deadline (R49) or to add work (R7, R37, R38). The user is told what moved. Today's preview-then-accept step is removed | Answer | decided | — |

### 9. Always true
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R45 | **Never drop work silently**: work that doesn't fit is shown as a shortfall with 3 options (add free time, lower hours, mark optional) | Code | existing | hard |
| R46 | **Same input → same plan** (no randomness; order of input doesn't matter) | Code | existing | hard |
| R47 | Every plan result has a confidence score and goes through the AI check when AI is available ([[A17 AI referee]]) | Answer | decided | — |

### 10. Breaking rules to make a deadline
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R48 | **Deadline check**: an algorithm judges, for every deadline, whether there is enough time to finish **with all rules kept** | Draft + Answer | decided | — |
| R49 | If not, the algorithm **breaks rules so the user makes the deadline** | Draft + Answer | decided | — |
| R50 | Rules that **may** be broken: same subject back to back (R25), rest times + class buffer (R2, R3), max hours per day + breaks + non-stop limit (R11, R12, R13), rest days + spare room (R6, R34). Today's code already skips the exam buffer day (R27) and puts a task at risk first (R16) | Answer | decided | — |
| R51 | **Least harmful first**: the mildest rule is broken first, and only if that is not enough the next one | Answer (order: Claude) | decided (order: answer sheet, see A05) | — |
| R52 | **Limits** while breaking (e.g. at most 8 h/day, breaks never under 5 min) | Answer (numbers: Claude) | decided (≤ 8 h/day, breaks ≥ 5 min, non-stop ≤ 150 min) | hard |
| R53 | **Do it + tell**: the plan is changed automatically, with a warning saying which rules were broken and why | Answer | decided | — |
| R54 | If even breaking every allowed rule is not enough: **warning as soon as it is detected** (not only near the deadline), plus the existing shortfall options | Answer | decided | — |
| R55 | Rules that are **never** broken: class and busy time, past and fixed sessions, the deadline itself, the 15-min grid, 30–120 min sessions | Claude (from R1, R9, R10, R17, R41) | decided (answer sheet) | hard |

### 11. Priority changes and the user's own order
| # | Rule | Source | Status | Kind |
|---|---|---|---|---|
| R56 | When the user **changes a task's priority** during the day, or **new information arrives from a newly added asset/Book**, the plan is **replanned automatically from tomorrow onward**; **today's missions stay as they are** | Answer | decided | — |
| R57 | The **order in which the user really does tasks** (what they pick first) is recorded and used **both** to **adjust the plan's order quietly** (only when deadlines allow) **and** to **suggest priority changes** that the user decides on | Answer | decided (method: pairwise model) | soft — never beats the deadline safety guard (R16) |

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> Every proposal in this table was accepted; **R36** is Claude's proposal for a lead item and waits for the lead's review.

## Part A — schedule by rules
*All rules, including these, are also in the table above.*

| Rule (from your draft) | Meaning decided | How (proposal, [[A05 Scheduling]]) |
|---|---|---|
| No studying non-stop | — | after `MAX_CONTINUOUS_MIN` in a row, a longer break |
| **No same subject** | two sessions of the same Course/Book are **never back to back** | strong penalty; only allowed when nothing else fits a deadline |
| Must have breaks | — | existing break between sessions stays |
| Long-term plan → clear deadlines | — | intermediate target dates for big Books/tasks |
| … more rules | *your `...`* | proposal: harder material in shorter sessions; reviews before exams |

### Breaking rules when a deadline is too near
Your explanation (2026-12-10): the rule-breaking part of the draft is for **when a deadline is too near**.

```mermaid
flowchart TD
    D[Every deadline] --> C{Enough time with all rules kept?}
    C -- yes --> OK[Normal plan, spare room kept]
    C -- no --> B[Break the mildest allowed rule]
    B --> C2{Enough now?}
    C2 -- no, more rules left --> B
    C2 -- yes --> T[Change the plan + tell the user which rules and why]
    C2 -- no, nothing left --> W[Warning right away + shortfall options]
```

- An algorithm **judges every deadline**: is there enough time to finish with all rules kept?
- If not, it **breaks rules so the user makes the deadline** — **least harmful first**, within **limits**.
- Breakable: same subject back to back, rest times + class buffer, max hours per day + breaks, rest days + spare room.
- The plan is changed **automatically, and the user is told** which rules were broken and why.
- If even that is not enough, a **warning is shown as soon as it is detected**.
- The **coefficient (hệ số)** is the **deadline-risk measure** that decides when and how much to break rules.
- **Spare room (sơ cua)** = free time kept in reserve, used first when a deadline gets tight.
- "Follow the user's intent" — the user can refuse one broken rule; hand-dragged sessions stay (R36, waiting for the lead's review).

Rules R48–R55 in the table; algorithm: [[A05 Scheduling#Deadline check and rule breaking]].

### Priority changes and learning the user's order
Decided by the lead (2026-12-10):
- Users sometimes **change a task's priority**; priorities can also be affected by **new information from a newly added asset/Book**. Then the schedule is **replanned automatically from tomorrow onward** — today's missions are not touched.
- The **order in which the user actually does tasks** is useful data for prioritizing. It is used **both** to **adjust the order of the plan** (when deadlines allow) **and** to **suggest priority changes** ("You always do OOP first — make it high priority?"), which the user accepts or not.

Algorithm (proposal): [[A05 Scheduling#Priority changes and the user's order]]. Rules R56–R57 in the table.

## Part B — schedule by the measuring scale
Difficulty, complexity, completion time, length → **create a schedule immediately** → after **1 week**, use strengths and weaknesses to **reschedule** to fit the user's ability (weak topics get more time and reviews, strong topics less).

## Part C — schedule Books
- **The user chooses what is scheduled**: when a Book or asset is created, the app **asks "Add to schedule?"**; the choice can be changed later **on the Book / asset page**. **One asset can be scheduled on its own.** Some Books are personal projects done in free time, so they are not scheduled unless chosen.
- **Lectures are scheduled automatically**; a switch on the lecture/Book page stops it **any time**.
- A chosen Book **without a deadline** is planned **after** all work that has a deadline.
- A Book with **no asset is not scheduled**.
- Book deadlines feed the plan; a Book linked to a task is planned for that task (not counted twice).

## Other rules
- Finished today's work → **more work is added automatically** (the next sessions are pulled forward).
- Weak topics from [[Exam module]] and [[Quiz game]] → **a review session** is scheduled.
- Confidence score + AI check ([[AI checking of algorithm results]]); benchmark and tests ([[AI instruction]]).

> [!check] Two conflicts with today's code — decided (2026-12-10)
> - Same-**course** grouping is removed; two sessions of the same **task** may still sit together (R25, R26).
> - **Every replan is automatic** and tells the user what moved; the preview step is removed (R44).

## Existing schedule extras (decided 2026-12-10)
| Extra | Decision |
|---|---|
| Focus timer (Pomodoro 25/5, logs real minutes) | **kept** |
| Export to calendar (.ics) | **kept** |
| Import class timetable (form / CSV) | **kept** — and it now also **creates the Courses** it names ([[Book]]) |
| "What should I study now?" (DSH-03) | **removed** — the Today tab and the butler's suggestions cover it ([[Removed features]]) |

## Two tabs in the Schedule module
Decided by the lead (2026-12-10).

| Tab | Shows | What the user can do |
|---|---|---|
| **1 · Today** | Only today: **missions** (= the study sessions planned for today), **tasks and Books due today**, **tasks and Books worked on today** (they have a mission today), **exams placed on today's lesson hours** | **mark done / partial / missed**, **start the focus timer** for a mission, **open the Book or task** |
| **2 · Calendar** | The existing full calendar: week / day / month views, drag, lock, free-time grid | everything the calendar does today |

```mermaid
flowchart LR
    S[Schedule module] --> T1[Today tab]
    S --> T2[Calendar tab]
    T1 --> M[Missions = today's sessions]
    T1 --> D[Tasks / Books due today]
    T1 --> W[Tasks / Books worked on today]
    T1 --> E[Exams on today's lesson hours]
```

### Today tab layout
> [!warning] Claude's proposal for a lead item, accepted on the answer sheet [[Answer sheet decisions]] (2026-12-10) — **waiting for the lead's review**
> **Overall layout**: the summary bar on top; right under it the items **due today** (pinned); then **one timeline by hour** (missions, exams on lesson hours); finished missions greyed out in place; one column on phones.

Decided by the lead (2026-12-10):

| Part | Shows | Actions |
|---|---|---|
| **Summary at the top** | done / left count, stars today (with milestone label), time studied today (counted by [[A22 Study time counting]]) | — |
| **Mission card** | time + length, Book / task + Course, **why it's here** (the planner's reason) | Done / Partial / Missed, focus timer, open |
| **Exam on a lesson hour** | class time + room/label, exam name + Course | quick practice button (weak-topic practice / Quiz game for that Course) |
| **Task / Book due today** | hours left, risk colour (red / amber / green) | Done button, open |
| **Finished mission** | stays in place, **greyed out**, with its status | — |

### Empty day and rest days
- **Empty day** (not a rest day, no missions): missions are **taken from the next days automatically**.
- **Rest days**: the user can set days they don't want to study — **weekly** (e.g. every Sunday) and **specific dates** (e.g. holidays). The planner puts no missions on them.
- **On a rest day**, the Today tab shows **"Rest day" + due items** (tasks/Books due today, exams on lesson hours) and a **"Study today" button**. Pressing it pulls missions from the next days into today, then **replans the other days**.
- **Deadline on a rest day**: the planner plans to **finish before** it. If the work is still not done, the deadline **stays on the rest day, with a warning**.

Algorithm details: [[A05 Scheduling#Rest days and empty days]].

## Tasks on lesson hours
Decided by the lead (2026-12-10). A **lesson hour** is a class time in the free-time grid (a *class* slot, which has a Course).

- Some tasks happen **during** a lesson hour, like an exam held in class. There is a **list of task types that can be placed on a lesson hour** — for now only **Exam**; it is built as a list so more types can be added later.
- **Placement is automatic, and the user can change it**: an exam whose deadline falls inside a lesson hour of the same Course is placed on that lesson hour; the user can move it to another lesson hour or remove it.
- In the calendar, the exam is drawn **on top of the class block** (the class stays underneath).
- The lesson hour gets a **mark — the task type icon** (e.g. an exam icon) — so it stands out from other lesson hours.
- The planner **still schedules study sessions before the exam**, as today: the deadline is the start of that class, and the exam buffer day is kept.

Algorithm details: [[A05 Scheduling#Tasks on lesson hours]].
