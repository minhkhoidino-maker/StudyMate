---
tags: [plan, module, Q2]
---
# Lecture module (Bài giảng)

Source: mind map top-left + your answers (2026-12-10). Part of [[Q2 Teaching]]. Algorithm: [[A12 Lecture pattern]].

> [!important] Now a module of its own (decided 2026-12-10)
> Lecture is **a module**, not just a button in a Book. Teaching moves here from chat, which became the global butler ([[Chat module]]). Inside the module: **Lecture → units → lessons**.

## What it is
From the user's own assets, the app builds a **personalized lecture** that teaches a Book from the basics to the hard parts. While studying, the user can point at what they don't understand and get it highlighted and explained.

## Structure
```mermaid
flowchart TD
    LM[Lecture module] --> L1[Lecture — one or several Books of a Course]
    L1 --> U1[Unit 1]
    L1 --> U2[Unit 2]
    U1 --> S1[Lesson 1.1]
    U1 --> S2[Lesson 1.2]
    U1 --> Q1[Unit quiz]
    U2 --> S3[Lesson 2.1]
    U2 --> Q2[Unit quiz]
    L1 --> CD[Cram drill]
    S1 --> GS[Guided solving on a problem]
```
| Level | What it is | Made from |
|---|---|---|
| **Lecture** | the whole path for one or several Books of the same Course | their assets, ordered by [[A12 Lecture pattern]] |
| **Unit** | a section of the lecture | a cluster of related assets ([[A02 Organize and connect]]) |
| **Lesson** | one step a student studies in one sitting | one or a few assets (existing, copied-and-refined, or new for a gap) |

## Inside a unit (brought back from the removed chat lesson mode)
| Part | What it does | Works with |
|---|---|---|
| **Unit quiz** | short quiz at the end of each unit | questions from [[A07 Question generation]], graded by [[A16 Answer grading]], feeds [[A08 Weak-point detection]] and [[A15 Star rewards]] |
| **Cram drill** | fast review before an exam | question picking like the [[Quiz game]] ([[A14 Question picker]]), focused on the Course's next exam and weak topics; can be scheduled before exams ([[A05 Scheduling]]) |
| **Guided solving** | step-by-step hints on a problem (hint → partial step → full solution) | AI hints, checked by [[A17 AI referee]]; results feed weak points |

You asked that these **work with the other features, functions and algorithms** — the table's last column is how. Proposals for the details are in [[A12 Lecture pattern]].

## How a lecture is built (summary of [[A12 Lecture pattern]])
1. The lecture creates a **pattern that organizes the Book** — the algorithm must be **clever** (your words).
2. **Use the information that already exists** first: the user's assets are reused before anything new is written.
3. It can **create new assets** (for gaps) or **refine the user's assets**, then **connect** them into one complete lecture.
4. If the user asks not to touch an asset → AI makes a **copy** and refines the copy.
5. When the user doesn't understand a spot, AI **highlights it in the content** and writes the **explanation in the asset's AI column** ([[Asset]]).

## How the user starts it
- a **"Create lecture" button** on the open Book ([[Book]]);
- the **butler**, on command ([[Chat module]]);
- inside the Lecture module (proposal: a list of the user's Books with "create lecture").

## Shared Books
A lecture made from a shared Book can be **personal** (shaped by that member's weak points) **or shared** with the group — the member chooses (decided 2026-12-10).

## When the Book changes
If a Book's assets change after its lecture was made (new or edited asset), the lecture is **rebuilt automatically and the user is told what changed** (decided 2026-12-10). In shared Books this happens on **every change**, also other members' edits, and the **changes are highlighted** in the lecture. Proposal: lessons already marked done stay done unless their assets changed.

## Scheduling
A lecture is **scheduled automatically** — **only if its Book(s) are chosen for scheduling**; a lecture spanning several Books is scheduled **as a whole** when **any** of its Books is chosen (decided 2026-12-10); the user can stop (or restart) its scheduling **any time** with a switch ([[Scheduling algorithm#Part C — schedule Books]]). Proposal: one mission per lesson; unit quizzes after the unit's last lesson; cram drill before the Course's next exam.

## Rules
- Algorithm first (order, units, gaps, reuse, quiz questions); AI writes, refines and gives hints ([[Global rules]]).
- AI's new/refined content is checked by [[A17 AI referee]] and marked as AI-written.
- New lecture assets are measured ([[A01 Asset measurement]]).

> [!check] Decided (2026-12-10)
> A lecture can take lessons from **several Books of the same Course** (not only one Book).

> [!check] Finished (decided 2026-12-10)
> - A **lesson** is finished when the **user marks it done**.
> - A **unit** is finished when **all its lessons are done**; the unit quiz is practice (it feeds weak points and stars) and does not block the unit.

## Open for the executing Claude to propose
- Nothing left here.
