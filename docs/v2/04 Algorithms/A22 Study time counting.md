---
tags: [algorithm, Q3]
id: A22
status: approved
---
# A22 Study time counting (hours studied)

> [!abstract] In one sentence
> Count the minutes a user really studied from the signals the app already has (focus timer, missions marked done, exam and Quiz game sessions), without counting the same minute twice.

> [!warning] Claude's proposal for a lead item, accepted on the answer sheet [[Answer sheet decisions]] (2026-12-10) — **waiting for the lead's review**
> The lead was to describe how hours are counted ([[Open questions]]); this note is the proposal that was accepted in the meantime.

## Data in
| Data | From | Why |
|---|---|---|
| Focus-timer runs (start, end, mission) | `frontend/src/components/FocusTimer.tsx` (logs real minutes today) | the most reliable signal |
| Missions marked done / partial / missed, planned length | [[A05 Scheduling]] | time when no timer ran |
| Exam start and submit times | [[Exam module]] | time spent on exams |
| Quiz game session start and end, time of each answer | [[Quiz game]], [[A14 Question picker]] | time spent in the game |

## Data out
| Output | Used by |
|---|---|
| Minutes studied per day (and per Course / Book) | [[A18 Progress aggregation]] (Daily, Weekly), Today tab summary ([[Scheduling algorithm]]) |
| Real time per asset | [[A01 Asset measurement]] personal calibration |

## Runs and storage
| | |
|---|---|
| **Runs when** | focus timer stops; a mission is marked; an exam is submitted; a Quiz game session ends; nightly merge of overlaps |
| **Reads** | those events |
| **Writes (where the result lives)** | StudyTimeEvent |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
1. **Focus timer** → its real minutes.
2. **Mission done without a timer** → the mission's planned length; **partial** → 50 %; **missed** → 0.
3. **Exam / Quiz game** → from start to submit (or leaving), **at most 3 h** per session; gaps with **no answer for more than 10 min** are cut out.
4. **No double counting**: all intervals of the day are merged; overlapping parts count once (e.g. a focus timer running during an exam).
5. Day boundary: midnight in `APP_TIMEZONE`, like [[A18 Progress aggregation]].

## Parameters (starting values, fixed by the benchmark)
| Name | Start | Meaning |
|---|---|---|
| `PARTIAL_SHARE` | 0.5 | share of the planned length for a partial mission |
| `SESSION_MAX_MIN` | 180 | cap for one exam / Quiz game session |
| `IDLE_CUT_MIN` | 10 | gap without answers that is cut out |

## Confidence score
Share of the day's minutes that came from the focus timer or answer timestamps (measured) rather than from planned lengths (assumed).

## AI check
None: exact counts skip the AI check ([[AI checking of algorithm results]]).

## Connections
- Fed by: focus timer, [[A05 Scheduling]], [[Exam module]], [[Quiz game]], [[A14 Question picker]].
- Feeds: [[A18 Progress aggregation]], [[A01 Asset measurement]].

## Benchmark & tests
- Tests: timer inside an exam counted once; partial mission = 50 %; a 4-hour exam capped at 3 h; a 15-minute idle gap removed; day boundary in the user's timezone.
- Benchmark: compare with a few students' own diary of study time for one week.

## Limitations
- Study away from the app (paper notes, a printed book) is not seen unless the user runs the focus timer.
- A mission marked done without a timer is trusted at its planned length.
