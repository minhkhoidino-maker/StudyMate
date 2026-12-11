---
tags: [plan, Q3]
---
# Q3. How can we navigate the progress of a student?

Source: mind map nodes *Accumulate → Storage → Progress* ([[Draft mind map (transcription)#1.3 Accumulate (Tích lũy)]]) + your answers.

```mermaid
flowchart BT
    A[Accumulate] --> S[Storage] --> P[Progress]
    P --> D[Daily]
    P --> W[Weekly]
```

## 1. Accumulate (Tích lũy)
Store the information used to **personalize** ("in short, store the information used to personalize"):

| What | Collected by | Used for |
|---|---|---|
| The user's **habits** (when they study, how long, how often they keep the plan) | [[A18 Progress aggregation]] | [[A05 Scheduling]] |
| The user's **strengths and weaknesses** | [[A08 Weak-point detection]] | reviews, Quiz game, exams, lecture |
| Assets made (1 / many) | [[A18 Progress aggregation]] | Daily, stars |
| Questions answered (exams, Quiz game, unit quizzes) | [[A16 Answer grading]] | Daily, weak points, stars |
| Tests done | [[Exam module]] | Daily, stars |
| Tasks completed | Tasks / planner | [[A05 Scheduling]] ("schedule will update based on what already exists") |

Stored in the database. You wrote "somehow, idk": the executing Claude designs the tables following the project's database rules (`AGENTS.md`, `docs/database.md`, Alembic migrations) and explains the design to you. Proposal for what is needed: star events, answer log with topic and credit, mastery per topic, session history (exists), asset measurements, referee logs ([[A17 AI referee]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **Database design**: Claude designs these tables following `AGENTS.md` (a separate `schema:` PR reviewed by the lead, Alembic migrations): Book, BookMember (role), Asset, AssetVersion, AssetLink (arrows), trash via a `deleted_at` column (purged after 30 days), StarEvent, AnswerLog, TopicMastery, RefereeLog, ButlerAction, StudyTimeEvent ([[A22 Study time counting]]).

## 2. Storage (Lưu trữ)
Holds study files, documents, assets and Books ([[Book]], [[Asset]]). Files now live inside Books (Library removed).

## 3. Progress (Quá trình)
### Daily
| Item | Shown how |
|---|---|
| Hours studied | number — counted by [[A22 Study time counting]] (answer sheet, waiting for the lead's review) |
| Streak | days in a row that reached the **daily star milestone** |
| Questions answered (quiz, exam, …) | number |
| Done / left | list `1. task name (show)` — others hidden behind **detail** |
| Assets made today | the count (0, 1, 5 …) |
| Stars today + label | from [[A15 Star rewards]] and [[A04 Star milestones]] |

- Everything has a **"show detailed"** button.
- How the numbers are produced: [[A18 Progress aggregation]].

### Weekly
- **Aggregate of the dailies**, with the weekly milestone ([[A04 Star milestones]]).
- **Extra weekly items (answer sheet 2026-12-10)**: stars per day (chart), change vs last week, top 3 weak topics, Books flagged this week, plan keep rate ([[A18 Progress aggregation]]).

## Weak and strong topics (decided 2026-12-10)
The Progress page shows a **list of weak and strong topics** ([[A08 Weak-point detection]]).

## 4. Stars
The currency that judges performance: [[Star]]; measured by [[Measurements]].

## Algorithms used
[[A18 Progress aggregation]] · [[A15 Star rewards]] · [[A04 Star milestones]] · [[A08 Weak-point detection]] · [[A16 Answer grading]]
