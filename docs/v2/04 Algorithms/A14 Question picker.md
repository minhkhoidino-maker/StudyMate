---
tags: [algorithm, Q2]
id: A14
status: approved
---
# A14 Question picker (Quiz game)

> [!abstract] In one sentence
> In the Quiz game, choose the next question so the user keeps practising what is weak, what is about to be forgotten, and what is just hard enough — and never sees the same question twice too soon.

Feature description: [[Quiz game]].

## Decided by the lead
- A game where the user is **asked continuously until they leave** ([[Quiz game]]).
- Questions from Books, assets, …; **random from all Books** or **one specific Book** ([[Quiz game]]).
- Results saved as a **quiz record in the Course**; random questions **sorted into their own Courses** ([[Quiz game]]).
- "Make sure the algorithms navigate where the user is weak at" ([[Quiz game]]).

> [!check] Due questions as missions (decided 2026-12-10)
> Questions due by the spaced-repetition model become a **short daily review mission** planned by [[A05 Scheduling]] (proposal: one mission of up to 15 due questions, about 10 minutes, only on days with due questions).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **FSRS from the start** (not Leitner first): default FSRS parameters, desired retention 0.9. Server-side cards; code exists on the unmerged branches `m4/schema-flashcards` and `m4/exm-14-fsrs`. This replaces today's browser-only `localStorage` schedule (ADR 0005 — see [[Conflicts with current code]]).

## Data in
| Data | From | Why |
|---|---|---|
| Question pool (selected Book or all Books) | [[A07 Question generation]] | candidates |
| Mastery per topic | [[A08 Weak-point detection]] | focus on weak topics |
| Last time each question was seen, and its result | answer history | spacing (forgetting) |
| Question difficulty | [[A09 Exam difficulty]] / [[A08 Weak-point detection]] | "just hard enough" |
| Questions already asked this session | session | no repeats |
| Credit 0–1 and missing key words of each answer | [[A16 Answer grading]] | next question, spacing (FSRS) rating |
| Maybe-luck / don't-know flags | [[A21 Effort and luck checks]] | ask the idea again sooner, in other words |
| Needs-review flag on assets | [[A18 Progress aggregation]] | pick those assets' questions more *(proposal from the logic review, 2026-12-10 — waiting for the lead's review)* |
| "Quiz me on …" from the butler | [[A20 Butler commands]] | same input as the Quiz game start |

## Data out
| Output | Used by |
|---|---|
| Next question | Quiz game screen |
| Answers in the game + time of each answer | [[A16 Answer grading]] (grading, which then feeds A08, A15, A18), [[A22 Study time counting]] (time in the game) |
| Quiz record per Course when the user leaves | Course page ([[Quiz game]]) |

## Runs and storage
| | |
|---|---|
| **Runs when** | a Quiz game session opens; after every answer |
| **Reads** | Question, TopicMastery, AnswerLog, review state per question |
| **Writes (where the result lives)** | review (FSRS) state per question (branch `m4/exm-14-fsrs` has the table), game session |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    ST[Start: one Book or all Books] --> POOL[Pool]
    POOL --> SC[1 · Score each question]
    SC --> PK[2 · Pick: best score, with a little randomness]
    PK --> AN[User answers] --> GR[A16 grade]
    GR --> UP[3 · Update mastery, spacing, stars]
    UP --> LEAVE{User left?}
    LEAVE -- no --> SC
    LEAVE -- yes --> SAVE[4 · Save quiz records per Course]
```
1. **Score** each question: `score = W_WEAK × (1 − mastery_topic) + W_DUE × (1 − recall_probability) + W_FIT × fit + W_NEW × unseen`
   - `recall_probability` from a spaced-repetition model (Leitner boxes at first; FSRS later if benchmarks show it helps);
   - `fit = 1 − |expected_success − TARGET_SUCCESS|`, expected success from the Elo model of [[A08 Weak-point detection]];
   - questions seen in the last `NO_REPEAT` turns get score 0.
2. **Pick** the top question, but with probability `EXPLORE` pick from the top 5 at random (keeps it game-like). In "all Books" mode, avoid the same Course twice in a row (interleaving, like [[A05 Scheduling]]).
3. **Update** after each answer: mastery ([[A08 Weak-point detection]]), the question's spacing state, stars ([[A15 Star rewards]]), Daily counts ([[A18 Progress aggregation]]).
4. **Save** when the user leaves (also on closing the page): one quiz record per Course touched, with its questions and score.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `W_WEAK`, `W_DUE`, `W_FIT`, `W_NEW` | 0.4, 0.3, 0.2, 0.1 | |
| `TARGET_SUCCESS` | 0.75 | aim for questions the user gets right about 3 times in 4 |
| `NO_REPEAT` | 10 | turns before a question may return |
| `EXPLORE` | 0.15 | randomness |
| Leitner boxes | 1, 2, 4, 8, 16 days | spacing at first |

## Confidence score
Mean confidence of the mastery values used (topics with few answers are uncertain → more exploration).

## AI check
The picker itself is not sent to AI each turn (that would make every question wait for AI). Per your rule, the *session* is checked when it ends: AI reviews the sequence and may suggest different weights; kept only if a replay on logged answers predicts better learning gains ([[A17 AI referee]]).

> [!check] Decided (2026-12-10)
> The game runs in **sessions of 15 questions**, made by the algorithms with AI help (so the AI check happens per session, not per question). **While the user answers, the next session is built in the background** — using the answers so far — and a **progress bar** shows when it is ready. If the user finishes first, the bar stays; it always lasts at least **30 seconds** (prep time).
>
> Algorithm change: steps 1–2 now pick **15 questions at once** (top scores, mixed difficulty, no repeats); when the current session is about half done, start building the next one from the updated mastery; then send it through [[A17 AI referee]]; show it after the prep time (`PREP_S = 30`).

## Connections
- Fed by: [[A07 Question generation]], [[A08 Weak-point detection]], [[A09 Exam difficulty]], [[A16 Answer grading]], [[A18 Progress aggregation]], [[A20 Butler commands]], [[A21 Effort and luck checks]].
- Feeds: [[A16 Answer grading]] → [[A08 Weak-point detection]], [[A15 Star rewards]], [[A18 Progress aggregation]], [[A22 Study time counting]].

## Existing code
`frontend/src/components/Flashcards.tsx`, `frontend/src/lib/practiceMode.ts`, exam answer flow; no spaced repetition exists in the code today.

## Benchmark & tests
- Simulated learners (known true mastery): does the picker raise simulated mastery faster than random picking?
- Tests: no repeat within `NO_REPEAT`; one-Book mode never leaves the Book; leaving mid-session saves a record.

## Limitations
- Needs some answer history before the weak/due parts work; early sessions are closer to random.

## What the research says
- **FSRS** models each card with stability, difficulty and retrievability, and schedules a review when recall probability falls to about 90 % (adjustable 70–97 %); it is used in Anki since 23.10 ([Expertium's FSRS explainer](https://expertium.github.io/Algorithm.html), [Anki FAQ](https://faqs.ankiweb.net/what-spaced-repetition-algorithm)).
- Elo-based adaptive systems choose the next item by its difficulty relative to the learner's current ability ([Pelánek 2016](https://www.fi.muni.cz/~xpelanek/publications/CAE-elo.pdf)).
