---
tags: [algorithm, Q3]
id: A15
status: approved
---
# A15 Star rewards (how many stars each action gives)

> [!abstract] In one sentence
> Every learning action gives stars in proportion to how much real learning it represents, measured by the algorithms — so a big, hard asset or a hard exam done well gives more than a tiny one.

## Decided by the lead
- Stars are earned when a student creates an asset, finishes an exam, finishes a small quiz, … ([[Star]]).
- Stars are the currency that judges performance; coins and the shop are removed ([[Star]], [[Removed features]]).
- "There's a need of how many stars will be given with each action" ([[Measurements]]).
- Stars for creating an asset **scale with its measurement** ([[Star]]).
- Exams: harder exam = more stars, scaled by the score ([[Exam module]]).
- Answers to questions made from flash cards earn stars like other answers (flash cards themselves are not answered).
- Flag: when a Book is done or its deadline passes, its stars are **totalled** for the user; a late Book does **not** reduce stars ([[Book]]).

> [!check] Shared Books (decided 2026-12-10)
> Stars for creating an asset in a shared Book go **only to its creator**; every member earns their own stars from studying it.

> [!check] More earning actions (decided 2026-12-10)
> - **Finishing a lecture lesson or unit** earns stars **scaled by its measured size** (like assets).
> - **A planned mission done as planned** earns a small fixed amount (`SESSION_BASE`).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> The reward table and its numbers are accepted as **starting values** (fixed by the persona benchmark). New earning action: a topic **leaves the weak list** → `WEAK_CLEARED` stars.

## Data in
| Data | From | Why |
|---|---|---|
| Asset created / grown | [[Asset]] + [[A01 Asset measurement]] via [[A10 Rating blend]] | stars by size |
| Answers (exam, quiz, Quiz game, unit quiz, cram drill, comparison) | [[A16 Answer grading]] | stars for correct answers, by difficulty |
| Exam finished: score, star value | [[A09 Exam difficulty]] | exam stars |
| Planner sessions done | [[A05 Scheduling]] | stars for keeping the plan (proposal) |
| Book flag | [[Book]] | Book total |
| `effort_factor` per asset; rapid-guess / maybe-luck flags per answer | [[A21 Effort and luck checks]] | stars only for real work |

## Data out
| Output | Used by |
|---|---|
| Star events (user, action, amount, Book, Course, time) | [[A04 Star milestones]], [[A18 Progress aggregation]], Book star total |

## Runs and storage
| | |
|---|---|
| **Runs when** | right after each learning action: asset saved and checked by A21, answer graded, mission done, exam submitted, weak topic cleared |
| **Reads** | Asset measurements, blended levels, AnswerLog, StudySession, Exam `star_value`, effort flags |
| **Writes (where the result lives)** | StarEvent (one row per reward, never deleted) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart LR
    E[Action happens] --> C{Counts?<br/>anti-farming checks}
    C -- no --> X[0 stars, logged]
    C -- yes --> F[base × size/difficulty factor]
    F --> K[daily cap per action type]
    K --> W[Write star event]
    W --> B[Add to Book and Course totals]
```
Proposed reward table (all numbers to be benchmarked with [[A04 Star milestones]] so a normal day lands in the middle):

| Action | Stars |
|---|---|
| Create an asset | `round(ASSET_K × completion_minutes / 10)`, min 0, max `ASSET_MAX`; 0 if `length` < `ASSET_MIN_LENGTH` |
| Asset edited later (re-measured by A01 after every edit) | only the **increase** in measured minutes counts, after the effort checks; **stars are never taken back** ([[A01 Asset measurement#When it runs]]) |
| Correct answer (exam, quiz, Quiz game, unit quiz, cram drill, comparison) | `ANSWER_BASE × difficulty_level` (level 1–5), partial credit scales it |
| Finish an exam | `star_value × score%` ([[A09 Exam difficulty]]) |
| Finish a lecture lesson (changed by Khoa 2026-12-13) | `ceil(words / 200)` (max 6) + links touching its assets (1 per prerequisite arrow, 0.5 per other arrow, max 3), rounded, 1 to 10; 0 under `ASSET_MIN_LENGTH` words. No AI difficulty or measured minutes: an introduction of 120 words earns 1, a 900-word lesson with 3 prerequisite arrows earns 8 |
| Finish a lecture unit | 20 % of its lessons' stars, at least 1 (no second count of the whole unit) |
| Planner session done as planned | `SESSION_BASE` |
| A topic leaves the weak list ([[A08 Weak-point detection]]) | `WEAK_CLEARED` (once per topic per 30 days) |
| Book flag (done or late) | no extra stars by default: the Book's total is shown to the user |

**Anti-farming checks**: stars are **effort and are never removed** (decided 2026-12-10), so every check happens **before** stars are given — see [[A21 Effort and luck checks]]: random junk, copy of the user's own asset, big paste in seconds, gibberish → no or fewer stars; content made by AI or cut from a file → fewer stars; rapid guesses and lucky-looking answers → fewer stars. An exam/quiz still needs at least `MIN_ANSWERED` real answers, and the same question answered again within `REPEAT_COOLDOWN` gives nothing.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `ASSET_K` | 1 | stars per 10 measured minutes |
| `ASSET_MAX` | 10 | cap per asset |
| `ASSET_MIN_LENGTH` | 30 words-equivalent | near-empty assets earn nothing |
| `ANSWER_BASE` | 0.5 | stars per correct answer at level 1 (rounded at the end of the day) |
| `MIN_ANSWERED` | 3 | today's value in `src/progress/rewards.py` |
| `REPEAT_COOLDOWN` | 1 day | |
| `SESSION_BASE` | 2 | |
| `WEAK_CLEARED` | 3 | stars when a topic leaves the weak list |
| daily caps | assets 40, answers 60 | |

## Confidence score
The reward itself is a fixed rule; its confidence is the confidence of its inputs (measurement, grading). When an input's confidence is low, the stars are still given (the user should not lose stars because of the algorithm), and the event is flagged for the AI check.

## AI check
AI does not decide stars. It checks the *inputs* (measurement, grading) through their own algorithms; if the referee replaces an input, the star event is recomputed ([[A17 AI referee]]).

## Connections
- Fed by: [[A01 Asset measurement]], [[A10 Rating blend]], [[A16 Answer grading]], [[A09 Exam difficulty]], [[A05 Scheduling]], [[A21 Effort and luck checks]].
- Feeds: [[A04 Star milestones]], [[A18 Progress aggregation]].

## Existing code
- `src/progress/rewards.py` (coins) has the right *shape* — pure functions, constants at the top, `MIN_ANSWERED` anti-farming — and can be rewritten into star rules before the coin parts are removed ([[Removed features]]).

## Benchmark & tests
- Simulate personas (light / normal / focused / cramming / farming) for 30 days; check that stars rank them in that order and that the farming persona does not beat the focused one.
- Tests: tiny asset = 0 stars; editing an asset by one word gives nothing; exam stars scale with score; stars are never removed after they are given; a fake asset (junk, copy, gibberish) gets none.

## Limitations
- Stars reward measurable activity, not real understanding; that is why exam and answer stars weigh difficulty.
- Extrinsic rewards can reduce interest for some students (see research).

## What the research says
- Gamification research is mixed; the best-supported concern is the **overjustification effect** (extrinsic rewards can undermine interest), and learners can chase streaks instead of learning ([Springer TechTrends 2024](https://link.springer.com/article/10.1007/s11528-024-00968-9), [CACM](https://cacm.acm.org/news/the-games-people-play)). Tying stars to real learning measures, not raw activity, is the design answer used here.
