---
tags: [algorithm, Q2, Q3]
id: A08
status: approved
---
# A08 Weak-point detection (what the user is weak at)

> [!abstract] In one sentence
> Keep, for every topic the user studies, an estimate of how well they know it — updated after every answer, weighted by question difficulty, fading with time — and call a topic "weak" when that estimate is low.

## Decided by the lead
- "Whatever the user gets wrong or is weak at, the exam has an algorithm to remind the user and evaluate" ([[Exam module]]).
- Reminders = **schedule a review** + **make a quiz asset** ([[Exam module]]).
- The Quiz game must "navigate where the user is weak at" ([[Quiz game]]).
- Store the user's **strengths and weaknesses** to personalize ([[Q3 Progress]]).
- Wrong answers to questions made from flash cards feed weak-point detection like any answer (flash cards are data assets — [[Asset]]).
- **Luck and effort** (decided 2026-12-10): a right answer that may be luck (too fast, "Not sure", far above the user's level) gives **smaller mastery credit** and the idea is **asked again later**; **rapid guesses are not counted**; **"Don't know" counts like wrong, without penalty**, and schedules a review ([[A21 Effort and luck checks]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> - **BKT (Bayesian Knowledge Tracing)** gives each topic a **% chance it is mastered**, updated after every answer (prior, learn, guess < 0.3, slip < 0.1). Elo stays for question difficulty and expected success. Code exists on the unmerged branch `m4/exm-20-bkt-elo`.
> - **Prerequisite graph** (ALEKS-style): the *prerequisite* arrows from [[A02 Organize and connect]] say what to study first — a weak topic whose prerequisite is also weak sends the review to the prerequisite; "learn next" = topics whose prerequisites are mastered.
> - Changing the weak-topic rule touches the frozen test `tests/exams/test_frozen_weak_topics.py` (lead's OK needed) — see [[Conflicts with current code]].

## Data in
| Data | From | Why |
|---|---|---|
| Every graded answer: question, topic/asset, credit 0–1, time | [[A16 Answer grading]] (exams, Quiz game, unit quizzes, cram drills, comparison) | evidence of knowing |
| Question difficulty | [[A09 Exam difficulty]] / [[A07 Question generation]] | a wrong answer on a hard question means less |
| Certainty the user gave (existing certainty matrix) | exams | sure-and-wrong is a stronger warning |
| Time since last practice | answers | forgetting |
| Per-answer flags: rapid guess, maybe luck, don't know + credit weight | [[A21 Effort and luck checks]] | mastery only from real knowledge |
| Prerequisite arrows between assets | [[A02 Organize and connect]] | review the prerequisite first (BKT + prerequisite graph) |

## Data out
| Output | Used by |
|---|---|
| Mastery 0–1 per (user, topic) + number of answers | [[A14 Question picker]], [[A12 Lecture pattern]], personalized exams ([[Exam module]]) |
| Weak list with severity | [[A05 Scheduling]] (review sessions), quiz asset creation ([[Exam module]]), Weekly progress ([[Q3 Progress]]) |
| Strong list | [[A05 Scheduling]] (less time) |
| Weak topics | [[A07 Question generation]] (more questions where the user is weak), [[A18 Progress aggregation]] (Weekly), [[A20 Butler commands]] ("what am I weak at?") |
| Question difficulty learned from answers (Elo) | [[A09 Exam difficulty]], [[A14 Question picker]] |
| Expected success of the user on a question | [[A21 Effort and luck checks]] ("above the user's level" = maybe luck) |
| Review missions to remind about | [[A23 Notification timing]] |

## Runs and storage
| | |
|---|---|
| **Runs when** | after every graded answer; nightly fading with time |
| **Reads** | AnswerLog (credit, flags), Question difficulty, AssetLink (prerequisites) |
| **Writes (where the result lives)** | TopicMastery (BKT state, Elo ability, last seen), Question difficulty |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    A[New graded answer] --> T[1 · Map to topic: asset / key concept]
    T --> E[2 · Expected success from mastery and difficulty]
    E --> U[3 · Update mastery: Elo-style]
    U --> F[4 · Apply forgetting since last practice]
    F --> W{"5 · mastery below WEAK_BELOW and enough answers?"}
    W -- yes --> R[Weak: review session + quiz asset from wrong answers]
    W -- no --> OK[Not weak]
```
1. **Topic** = the source asset of the question (and its Book); key concepts as finer topics when the asset is large.
2. **Expected success** `p = 1 / (1 + e^{−(θ − b)})`, θ = user's ability on that topic, b = question difficulty (Rasch / Elo).
3. **Update**: `θ ← θ + K × (credit − p)`; the question's difficulty is updated the other way (`b ← b − K_item × (credit − p)`), so difficulties learn from everyone's answers. "Sure and wrong" (certainty matrix) uses a larger K.
4. **Forgetting**: mastery shown to other algorithms = `σ(θ)` × a decay `e^{−days_since / HALF_LIFE}` blended toward the prior, so old knowledge slowly counts less.
5. **Weak** when mastery < `WEAK_BELOW` and there are at least `MIN_ANSWERS` answers on the topic; **strong** when > `STRONG_ABOVE`.

**Reminders** when a topic becomes weak: [[A05 Scheduling]] inserts a review session; the wrong answers are turned into a Quiz / Flash card asset in the related Book ([[Exam module]]).

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `K` | 0.4 (shrinks as answers grow: `K = 0.4 / (1 + 0.05 n)`) | learning speed of ability |
| `K_item` | 0.2 | learning speed of question difficulty |
| `HALF_LIFE` | 21 days | forgetting speed |
| `WEAK_BELOW` | 0.7 (same as today) | weak threshold |
| `STRONG_ABOVE` | 0.9 | strong threshold |
| `MIN_ANSWERS` | 3 | avoid calling a topic weak after one answer |

## Confidence score
`n / (n + 5)` where n = answers on the topic (more answers, more sure).

## AI check
AI receives the topic's recent answers (question, user answer, correct answer) and says whether the mistakes show a real gap or careless errors. The referee keeps AI's verdict only if it agrees with the direction of the evidence (it cannot call a topic strong when most recent answers are wrong) — verifier: whether the next answers on that topic confirm it ([[A17 AI referee]]).

## Connections
- Fed by: [[A16 Answer grading]], [[A09 Exam difficulty]], [[A07 Question generation]], [[A02 Organize and connect]], [[A21 Effort and luck checks]].
- Feeds: [[A05 Scheduling]], [[A14 Question picker]], [[A12 Lecture pattern]], [[A07 Question generation]], [[A18 Progress aggregation]], [[A09 Exam difficulty]], [[A20 Butler commands]], [[A21 Effort and luck checks]], [[A23 Notification timing]].

## Existing code
`src/exams/mastery.py`: level = mean credit of the latest 10 answers per topic, weak below 0.7; `topic_key()` folds spellings. This proposal keeps that as the simple baseline and adds difficulty and forgetting. Benchmark both.

## Benchmark & tests
- On logged answers: predict the next answer (log-loss / AUC) — compare today's mean-of-10, Elo, and BKT.
- Tests: one wrong answer never makes a topic weak; many right answers make it strong; long inactivity lowers mastery.

## Limitations
- Topics must be defined well; one big asset mixes several ideas.
- Elo ratings are not unbiased and need tuning; they assume item difficulty stays fixed while the student learns.

## What the research says
- The **Elo rating system** estimates student skill and item difficulty together, each answer being a "match"; it is built on the Rasch model and widely used in adaptive learning ([Pelánek 2016](https://www.fi.muni.cz/~xpelanek/publications/CAE-elo.pdf)); later work found its ratings biased and context-dependent ([Keeping Elo alive, 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12784335)).
- **Bayesian Knowledge Tracing** uses four parameters — prior, learn, guess, slip — usually with guess < 0.3 and slip < 0.1 to avoid degenerate models ([pyBKT paper](https://arxiv.org/pdf/2105.00385), [interactive explainer](https://www.cs.williams.edu/~iris/res/bkt-balloon/index.html)).
