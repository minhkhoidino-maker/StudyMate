---
tags: [plan, Q2, Q3]
---
# Measurements

> [!quote]- Your original draft text (kept as you wrote it)
> As mention star is the currency to view how a student doing. There a need of how many star will get with each actions
> There will be 2 main parameters:
> - User parameter: User will decide how hard/long an asset or an exam is. There should be 5 level in this parameter.
> - Algorithm parameter: the algorithms will calculate how hard/long an asset or exam will be

## Why measure
Stars must reflect real learning, so the app needs to know **how much, how hard, how complex and how long** each asset and exam is. These numbers also drive the schedule and exams.

## The two parameters
| Parameter | Who sets it | Scale | Details |
|---|---|---|---|
| **User parameter** | the user | **5 levels** for *hard* and for *long* | for assets; for exams **twice**: a **target level** when creating, a **felt level** after finishing |
| **Algorithm parameter** | [[A01 Asset measurement]] (assets), [[A09 Exam difficulty]] (exams) | length, difficulty, complexity, completion time → also mapped to 1–5 | has a **confidence score**; checked by AI when AI is available ([[A17 AI referee]]) |

The algorithm's four steps (confirmed by you): **length → difficulty → complexity → completion time** ([[Algorithms]]).

## When they disagree: blend both
- Decided: **blend both**. Weights start at **1 : 1** (answer sheet 2026-12-10); the benchmark fixes them ([[A10 Rating blend]]).
- Proposal: [[A10 Rating blend]] — the algorithm's weight grows with its confidence, and a user who always rates higher or lower than the algorithm has that habit corrected.

## Who uses the result
| Used by | For |
|---|---|
| [[A15 Star rewards]] / [[Star]] | how many stars an action gives |
| [[A05 Scheduling]] / [[Scheduling algorithm]] | how long Books and tasks take; shorter sessions for complex material |
| [[A09 Exam difficulty]] / [[Exam module]] | exam difficulty and star value |
| [[A07 Question generation]], [[A12 Lecture pattern]] | question difficulty; lecture order (easy → hard) |
