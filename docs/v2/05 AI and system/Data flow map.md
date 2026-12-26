---
tags: [plan, algorithm, map]
---
# Data flow map — what data goes to which algorithm, and why

> [!info] Three views of the same thing
> 1. **Diagrams** below (data → algorithms → screens).
> 2. **Full table** of every piece of data: where it comes from, which algorithm uses it, for what purpose.
> 3. A movable board: open [[Data flow.canvas]] (Obsidian Canvas) to drag the boxes around.
>
> Algorithm details: [[Algorithms]]. The same flows told step by step for the report: [[System logic]]. Data marked *pending* waits for a decision of yours ([[Open questions]]).

## 1. Diagrams

### 1a. Where data comes from → first algorithm that uses it
```mermaid
flowchart LR
    subgraph U[What the user gives]
        F[Files: PDF, DOCX, PPTX, XLSX, MD, code]
        IM[Images]
        VI[Video / video link]
        AS[Assets the user writes]
        AR[Arrows + labels the user draws]
        RT[User 5-level ratings]
        TK[Tasks: title, description, deadline]
        FT[Free time, classes, preferences]
        BK[Book: name, deadline, Course]
        CQ[Chat questions + attachments]
        MV[Sessions moved by hand]
    end
    subgraph B[What the user does]
        ANS[Answers: exam, Quiz game, unit quiz, cram drill, comparison]
        SES[Sessions done / missed]
        TIME[Study time — pending]
    end
    subgraph X[Outside]
        WEB[Web search results — no-file case]
        AI[AI results]
    end
    F --> A13[A13 File→Book]
    IM --> A03[A03 OCR]
    VI --> A13
    WEB --> A13
    AS --> A01[A01 Measure]
    AR --> A02[A02 Organize]
    RT --> A10[A10 Blend]
    TK --> A06[A06 Task link]
    FT --> A05[A05 Schedule]
    BK --> A05
    MV --> A05
    CQ --> A19[A19 Chat context]
    CQ --> A20[A20 Butler]
    ANS --> A16[A16 Grading]
    SES --> A05
    SES --> A18[A18 Progress]
    TIME --> A18
    AI --> A17{{A17 Referee}}
```

### 1b. Algorithm → algorithm
*Generated on 2026-12-10 from the **Data out** table of every algorithm note, so it always matches the notes. Step-by-step reading: [[System logic]].*
```mermaid
flowchart TD
    A01[A01 Asset measurement]
    A02[A02 Organize + connect]
    A03[A03 OCR + image understanding]
    A04[A04 Star milestones]
    A05[A05 Scheduling]
    A06[A06 Task understanding]
    A07[A07 Question generation]
    A08[A08 Weak-point detection]
    A09[A09 Exam difficulty]
    A10[A10 Rating blend]
    A12[A12 Lecture pattern]
    A13[A13 File to Book conversion]
    A14[A14 Question picker]
    A15[A15 Star rewards]
    A16[A16 Answer grading]
    A18[A18 Progress aggregation]
    A19[A19 Chat context retrieval]
    A20[A20 Butler commands]
    A21[A21 Effort + luck checks]
    A22[A22 Study time counting]
    A23[A23 Notification timing]
    A01 --> A02
    A01 --> A05
    A01 --> A06
    A01 --> A07
    A01 --> A09
    A01 --> A10
    A01 --> A12
    A01 --> A15
    A01 --> A21
    A02 --> A06
    A02 --> A07
    A02 --> A08
    A02 --> A12
    A02 --> A19
    A02 --> A21
    A03 --> A01
    A03 --> A07
    A03 --> A13
    A04 --> A05
    A04 --> A18
    A04 --> A23
    A05 --> A15
    A05 --> A18
    A05 --> A20
    A05 --> A22
    A05 --> A23
    A06 --> A05
    A07 --> A08
    A07 --> A09
    A07 --> A14
    A07 --> A16
    A08 --> A05
    A08 --> A07
    A08 --> A09
    A08 --> A12
    A08 --> A14
    A08 --> A18
    A08 --> A20
    A08 --> A21
    A08 --> A23
    A09 --> A07
    A09 --> A08
    A09 --> A10
    A09 --> A14
    A09 --> A15
    A10 --> A05
    A10 --> A09
    A10 --> A15
    A12 --> A01
    A12 --> A07
    A13 --> A01
    A13 --> A02
    A13 --> A03
    A13 --> A12
    A14 --> A16
    A14 --> A22
    A15 --> A04
    A15 --> A18
    A16 --> A01
    A16 --> A07
    A16 --> A08
    A16 --> A09
    A16 --> A14
    A16 --> A15
    A16 --> A18
    A16 --> A21
    A18 --> A01
    A18 --> A04
    A18 --> A05
    A18 --> A14
    A18 --> A20
    A20 --> A05
    A20 --> A06
    A20 --> A07
    A20 --> A12
    A20 --> A13
    A20 --> A14
    A20 --> A19
    A20 --> A23
    A21 --> A08
    A21 --> A14
    A21 --> A15
    A22 --> A01
    A22 --> A18
    A23 --> A18
```
*Every arrow above also passes through [[A17 AI referee]] when AI is available (not drawn, to keep the picture readable).*

### 1c. Algorithms → what the user sees
```mermaid
flowchart LR
    A01[A01 Measure] --> CARD[Asset + Book cards: levels, time]
    A10[A10 Blend] --> CARD
    A02[A02 Organize] --> WB[Book whiteboard + graph view]
    A12[A12 Lecture] --> WB
    A13[A13 File→Book] --> WB
    A03[A03 OCR] --> WB
    A05[A05 Schedule] --> SCH[Schedule page]
    A06[A06 Task link] --> SCH
    A07[A07 Questions] --> EX[Exams]
    A09[A09 Exam difficulty] --> EX
    A16[A16 Grading] --> EX
    A14[A14 Picker] --> QG[Quiz game]
    A08[A08 Weak points] --> EX
    A08 --> SCH
    A15[A15 Stars] --> PR[Progress: Daily / Weekly]
    A04[A04 Milestones] --> PR
    A18[A18 Progress] --> PR
    A18 --> DB[Dashboard]
    A19[A19 Chat context] --> CH[Butler chat]
    A20[A20 Butler] --> CH
```

## 2. Full table — every piece of data

### 2a. Data the user gives
| Data | Comes from | Goes to | Purpose |
|---|---|---|---|
| File (PDF, DOCX, PPTX, ODP, TXT, MD, code) | upload | [[A13 File to Book conversion]] | cut into assets of the right format |
| **XLSX** sheet | upload | [[A13 File to Book conversion]] | term/definition → flash cards, question/answer → quiz, other → table |
| Image (alone or inside a file) | upload | [[A03 OCR and image understanding]] | text, diagram lines, table rows |
| Video file / video link | upload / asset | [[A13 File to Book conversion]], [[A01 Asset measurement]] | video asset; duration counts in completion time |
| Upload choice: new Book / asset in Book X / merge into asset Y | upload dialog | [[A13 File to Book conversion]] | where the content goes |
| Asset content (text, quiz, flash card, comparison, image, video, links) | [[Asset]] | [[A01 Asset measurement]], [[A07 Question generation]], [[A02 Organize and connect]], [[A19 Chat context retrieval]] | measure; make questions; find relationships; answer chat |
| Arrows + labels drawn by the user | whiteboard | [[A02 Organize and connect]], [[A12 Lecture pattern]] | kept as strongest relationships; lecture order |
| Asset positions | whiteboard | [[A02 Organize and connect]] | Undo; move as little as possible |
| "Don't touch" flag on an asset | the user | [[A12 Lecture pattern]] | refine a copy instead |
| User's 5-level rating of an asset (hard / long) | asset form | [[A10 Rating blend]] | blended level |
| Exam **target** level | exam form | [[A10 Rating blend]] → [[A09 Exam difficulty]] | blended exam difficulty |
| Exam **felt** level | after the exam | [[A09 Exam difficulty]], [[A10 Rating blend]] | correct difficulty; learn the user's bias |
| Book: name, description, date created, deadline, Course | Book form | [[A05 Scheduling]], [[A06 Task understanding]], [[A13 File to Book conversion]] | plan Book work; link tasks; "Unsorted" Course |
| Book done button / deadline passed (flag) | Book | [[A15 Star rewards]], [[A18 Progress aggregation]] | total the Book's stars; done/late label |
| Task: title, description, type, deadline, priority, est. hours | task form | [[A06 Task understanding]], [[A05 Scheduling]] | link to Books; type and effort; plan it |
| Free-time grid, classes, busy slots, preferences | Schedule settings | [[A05 Scheduling]] | when the user can study |
| Sessions moved by hand | Schedule page | [[A05 Scheduling]] | fixed sessions; "follow the user's intent" (meaning open) |
| Chat question + attached asset/Book | butler | [[A19 Chat context retrieval]] | find the relevant passages |
| Butler command + the page/selection the user is on + the user's own-words confirmation | butler | [[A20 Butler commands]] | turn it into a plan of actions, then run them through the normal algorithms (live, with Stop + undo) |
| Question asked during a lecture | lecture view | [[A12 Lecture pattern]] | highlight + explanation in the AI column |
| Quiz game mode (one Book / all Books) | Quiz game | [[A14 Question picker]] | the question pool |
| Study time events | focus timer, missions, exams, Quiz game via [[A22 Study time counting]] | [[A18 Progress aggregation]] | hours studied |

### 2b. Data produced by what the user does
| Data | Comes from | Goes to | Purpose |
|---|---|---|---|
| Answers (exam, Quiz game, unit quiz, cram drill, comparison) + Sure / Not sure / Don't know + answer time | exams, games, lectures, assets | [[A16 Answer grading]] | credit 0–1 |
| Graded answers (credit, topic, time) | [[A16 Answer grading]] | [[A08 Weak-point detection]], [[A15 Star rewards]], [[A09 Exam difficulty]], [[A18 Progress aggregation]], [[A14 Question picker]] | mastery; stars; item difficulty; counts; next question |
| Certainty given with an answer | exams (existing certainty matrix) | [[A08 Weak-point detection]] | sure-and-wrong is a stronger signal |
| Sessions done / partial / missed | Schedule | [[A05 Scheduling]], [[A18 Progress aggregation]], [[A15 Star rewards]] | remaining work; done/left; stars |
| Task priority changed during the day | task form / Schedule | [[A05 Scheduling]] | automatic replan from tomorrow onward (today unchanged) |
| Order the user really does missions in (which one first) | Schedule / Today tab / focus timer | [[A05 Scheduling]] | learn the user's order: adjust the plan quietly + suggest priority changes |
| Exam finished (score) | exams | [[A15 Star rewards]], [[A18 Progress aggregation]] | stars; tests done |
| Real time spent on assets | [[A18 Progress aggregation]] (needs the hours method) | [[A01 Asset measurement]] | personal time calibration |

### 2c. Data produced by algorithms (passed between them)
| Data | Produced by | Goes to | Purpose |
|---|---|---|---|
| Length, difficulty, complexity, completion minutes, levels, confidence | [[A01 Asset measurement]] | [[A10 Rating blend]], [[A05 Scheduling]], [[A06 Task understanding]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A02 Organize and connect]], [[A15 Star rewards]] | foundation numbers |
| Blended levels | [[A10 Rating blend]] | [[A15 Star rewards]], [[A05 Scheduling]], [[A09 Exam difficulty]] | one agreed number |
| Suggested arrows, clusters, layout | [[A02 Organize and connect]] | whiteboard, [[A12 Lecture pattern]], [[A06 Task understanding]], [[A19 Chat context retrieval]] | relationships and order |
| OCR text, diagram lines, image type, gave-up flag | [[A03 OCR and image understanding]] | [[A13 File to Book conversion]], [[A01 Asset measurement]], [[A07 Question generation]] | images become readable content |
| Assets + heading tree + source order | [[A13 File to Book conversion]] | [[A01 Asset measurement]], [[A02 Organize and connect]], [[A12 Lecture pattern]] | Book structure |
| Task links, type, effort, unlinked flag | [[A06 Task understanding]] | [[A05 Scheduling]] | plan the right work |
| Questions (+ difficulty) | [[A07 Question generation]] | [[A14 Question picker]], [[A09 Exam difficulty]], exams | practice and exams |
| Mastery, weak / strong lists | [[A08 Weak-point detection]] | [[A05 Scheduling]], [[A14 Question picker]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A18 Progress aggregation]] | reviews, focus, quiz assets |
| Question difficulty learned from answers | [[A08 Weak-point detection]] | [[A09 Exam difficulty]], [[A14 Question picker]] | better ratings over time |
| Exam level, star value | [[A09 Exam difficulty]] | [[A15 Star rewards]], exam card | exam stars |
| Star events | [[A15 Star rewards]] | [[A04 Star milestones]], [[A18 Progress aggregation]], Book totals | progress |
| Daily / weekly thresholds | [[A04 Star milestones]] | [[A18 Progress aggregation]] | labels, streak |
| Study sessions, shortfalls, deadline-risk coefficient, rules broken | [[A05 Scheduling]] | Schedule page, [[A18 Progress aggregation]], [[A15 Star rewards]] | the plan |
| Habit profile | [[A18 Progress aggregation]] | [[A05 Scheduling]] | personalize the plan |
| Lecture path, gaps | [[A12 Lecture pattern]] | whiteboard, AI (gaps only) | the lecture |
| Passages | [[A19 Chat context retrieval]] | chat AI | grounded answers |
| Plan of actions, executed actions + undo log | [[A20 Butler commands]] | the pages (live edit), butler history | the butler's work, stoppable and undoable |
| Effort factor per asset; rapid-guess / maybe-luck / don't-know flags per answer | [[A21 Effort and luck checks]] | [[A15 Star rewards]], [[A08 Weak-point detection]], [[A14 Question picker]] | stars only for real work; mastery only from real knowledge |
| Both results + scores + decision | [[A17 AI referee]] | logs, win-rate table | learn when AI is better (hidden from the user) |

## 3. What leaves the data picture
Coins, coin events, wallet, shop items, skins, the penguin's state and old Library files are no longer produced or used ([[Removed features]]).

## 4. Added on 2026-12-10 (answer sheet)

| Data | From | To | Why |
|---|---|---|---|
| Focus-timer minutes, mission status, exam / Quiz game start and end times | timer, Schedule, Exam, [[Quiz game]] | [[A22 Study time counting]] | hours studied |
| Minutes studied per day | [[A22 Study time counting]] | [[A18 Progress aggregation]], Today tab | Daily / Weekly |
| Notification opened or ignored, hour sent | notification bell | [[A23 Notification timing]] | learn the best hour |
| Prerequisite arrows | [[A02 Organize and connect]] | [[A08 Weak-point detection]] | what to review first |

## 5. Added on 2026-12-10 (logic review)
Every algorithm note now has a **Runs and storage** table (when it runs, what it reads, where its result lives), and every link is written on both sides (sender's *Data out* and receiver's *Data in*).

| Data | From | To | Why |
|---|---|---|---|
| This week's label, two weeks in a row *(proposal)* | [[A04 Star milestones]] | [[A05 Scheduling]] | next week's load × 0.85 or × 1.10 |
| Today's label still low at 20:00 *(proposal)* | [[A04 Star milestones]] | [[A23 Notification timing]] | one gentle reminder |
| Asset status: last studied, needs review *(proposal)* | [[A18 Progress aggregation]] | asset card, [[A05 Scheduling]], [[A14 Question picker]] | review the forgotten and the weak |
| Butler actions | [[A20 Butler commands]] | [[A05 Scheduling]], [[A06 Task understanding]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A13 File to Book conversion]], [[A14 Question picker]], [[A19 Chat context retrieval]] | the butler works through the normal algorithms |
| Plan, weak topics, summaries | [[A05 Scheduling]], [[A08 Weak-point detection]], [[A18 Progress aggregation]] | [[A20 Butler commands]] | answers from real numbers |
| Graded answer + certainty + time | [[A16 Answer grading]] | [[A21 Effort and luck checks]] | luck checks before mastery and stars |
| Lecture assets | [[A12 Lecture pattern]] | [[A01 Asset measurement]], [[A07 Question generation]] | measured and practised like any asset |
