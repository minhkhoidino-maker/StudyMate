---
tags: [algorithm, Q3]
id: A18
status: approved
---
# A18 Progress aggregation (Daily, Weekly, streak)

> [!abstract] In one sentence
> Collect the day's learning events into the Daily panel (hours, streak, questions, done/left, assets made, stars), sum days into the Weekly view, and keep the habit and strength/weakness data used to personalize.

Feature description: [[Q3 Progress]].

## Decided by the lead
- Daily: hours studied, streak, questions answered, done / left (list `1. task name (show)`, others hidden behind "detail"), assets made (the count), "show detailed" ([[Q3 Progress]]).
- Weekly = aggregate of the dailies; the executing Claude proposes extra weekly items and asks ([[Q3 Progress]]).
- Streak continues only on days that reach the **daily star milestone** ([[Q3 Progress]]).
- Accumulate: user habits, strengths and weaknesses, assets made, quiz questions answered, tests done, tasks completed ([[Q3 Progress]]).
- **Hours studied** are counted by [[A22 Study time counting]] (answer sheet, waiting for the lead's review).

## Data in
| Data | From | Why |
|---|---|---|
| Star events | [[A15 Star rewards]] | stars, streak |
| Milestones | [[A04 Star milestones]] | labels, streak rule |
| Answers | [[A16 Answer grading]] | questions answered |
| Assets created | [[Asset]] | count |
| Planner sessions (done/partial/missed) | [[A05 Scheduling]] | done / left list, habits |
| Exams finished | [[Exam module]] | tests done |
| Weak / strong topics | [[A08 Weak-point detection]] | Weekly (proposal) |
| Study time events | [[A22 Study time counting]] | hours studied |
| Hour-slot response rates | [[A23 Notification timing]] | habit profile (best hours) |
| Minutes studied per day | [[A22 Study time counting]] | hours studied (Daily / Weekly) |

## Data out
| Output | Used by |
|---|---|
| Daily panel numbers + label | Progress page / Dashboard ([[Q3 Progress]]) |
| Weekly summary | Progress page |
| Streak length | Daily panel |
| Habit profile (usual study hours, usual session length, share of sessions done as planned) | [[A05 Scheduling]] |
| Real time per asset | [[A01 Asset measurement]] calibration |
| Days the user was active | [[A04 Star milestones]] (ignore never-opened days when computing levels) |
| Asset status: last studied, minutes this week, **needs review** flag | asset card, [[A05 Scheduling]] (review mission), [[A14 Question picker]] (pick more) *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |
| Daily / Weekly summaries | [[A20 Butler commands]] ("how did I do this week?") |

## Runs and storage
| | |
|---|---|
| **Runs when** | when Progress or the Dashboard opens (sums on the fly); Sunday night for the weekly summary, habit profile and asset status |
| **Reads** | StarEvent, AnswerLog, StudyTimeEvent, StudySession, TopicMastery |
| **Writes (where the result lives)** | habit profile (per user), asset status on Asset (`last_studied_at`, `needs_review`) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Feedback loop — asset status
> [!warning] Proposal from the logic review (2026-12-10), asked for in the team meeting — **waiting for the lead's review**
> Every Sunday night (and when an asset is studied) the weekly summary goes back to the assets: each asset gets `last_studied_at`, minutes this week, and a **needs review** flag when its topic is weak in [[A08 Weak-point detection]] **or** it was not studied for `REVIEW_GAP_DAYS` (start 14) while its Book is scheduled. The flag shows on the asset card; [[A05 Scheduling]] plans a review mission and [[A14 Question picker]] picks its questions more. The flag clears after a review with credit ≥ 0.7. The week's label also changes next week's load ([[A04 Star milestones#Feedback loop — milestones change what happens next]]).

## Workflow
```mermaid
flowchart LR
    EV[All learning events of the day] --> D[1 · Daily totals]
    D --> L[2 · Label from A04 milestones]
    L --> SK[3 · Streak]
    D --> W[4 · Weekly = sum of 7 days + proposals]
    D --> H[5 · Habit profile]
```
1. **Daily totals** in the user's timezone (existing `APP_TIMEZONE`): stars, questions answered, tests done, assets made, sessions done/left, hours ([[A22 Study time counting]]).
2. **Label** from [[A04 Star milestones]].
3. **Streak** (rest days are skipped: they neither add to nor break the streak — decided 2026-12-10): +1 if today's stars ≥ the streak milestone; reset to 0 after a day below it. (Today's existing code has an *answer* streak for coins; it is removed — [[Removed features]].)
4. **Weekly** = sums of the 7 days + weekly label. **Extras decided on the answer sheet**: stars per day chart, change vs last week, top 3 weak topics, Books flagged this week, plan keep rate.
5. **Habit profile**: usual study start/end times, average session length, share of sessions done as planned.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| day boundary | midnight local | |
| list size before "detail" | 1 visible item (as in your sketch) | |
| habit window | last 28 days | |

## Confidence score
Counts are exact (confidence 1) except hours (depends on the method you choose) and the habit profile (`days / 28`).

## AI check
Counts are not sent to AI (they are exact sums). The *proposed* weekly text summary, if built, is a text result and goes through [[A17 AI referee]].

> [!check] Decided (2026-12-10)
> **Exact counts skip the AI check** (nothing for AI to improve); text summaries are still checked.

## Connections
- Fed by: [[A15 Star rewards]], [[A04 Star milestones]], [[A16 Answer grading]], [[A05 Scheduling]], [[A08 Weak-point detection]], [[A22 Study time counting]], [[A23 Notification timing]].
- Feeds: [[A04 Star milestones]], [[A05 Scheduling]], [[A01 Asset measurement]], [[A14 Question picker]], [[A20 Butler commands]].

## Existing code
`src/progress/service.py`, `frontend/src/pages/progress/ProgressPage.tsx`, `frontend/src/lib/weeklyReport.ts`, `frontend/src/components/FocusTimer.tsx` (a possible source for hours — your decision).

## Benchmark & tests
- Tests: day boundary in the user's timezone; streak resets correctly; weekly equals the sum of dailies.

## Limitations
- Hours studied are only as good as [[A22 Study time counting]]: time spent away from the app (paper notes, a printed book) is not seen.
