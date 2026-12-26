---
tags: [algorithm, Q2, Q3]
id: A09
status: approved
---
# A09 Exam difficulty in stars

> [!abstract] In one sentence
> Rate each exam's difficulty from its questions (how hard each question is, how many, how long) on the 1–5 star scale, blend it with what the user said, and turn it into how many stars the exam is worth.

## Decided by the lead
- "Exam will have stars that rate the difficulty of each test separately → how to measure? → find an algorithm" ([[Draft mind map (transcription)]]).
- Same stars as the currency: **harder exam = more stars, scaled by the score** ([[Exam module]], [[Star]]).
- The user rates the exam twice: **target level** when creating, **felt level** after ([[Measurements]]).
- User and algorithm ratings are **blended** ([[Measurements]]).
- Exams can come from one Book, several Books, a whole Course, or selected assets ([[Exam module]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **Feature-based Elo** (as Duolingo does): a new question that nobody has answered yet gets a starting difficulty from its features (question type, length, level of its source asset, number of key terms), learned from questions that already have answers; plain Elo updates it afterwards.

## Data in
| Data | From | Why |
|---|---|---|
| Questions: type, source asset, difficulty `b` | [[A07 Question generation]], [[A08 Weak-point detection]] (item difficulty learned from answers) | exam difficulty is built from question difficulty |
| Source asset difficulty | [[A01 Asset measurement]] | for new questions with no answer history |
| Share correct per question (p-value) | [[A16 Answer grading]] | real difficulty once people answered |
| Exam length, time limit | exam settings | longer/timed exams are harder |
| User target and felt level | exam form, after-exam prompt | [[A10 Rating blend]] |

## Data out
| Output | Used by |
|---|---|
| Exam difficulty level 1–5 (blended) | exam card, [[A15 Star rewards]] |
| `star_value` (stars for a perfect score) | [[A15 Star rewards]] |
| Updated question difficulties after the exam | [[A08 Weak-point detection]], [[A07 Question generation]] |
| Algorithm level 1–5 + confidence of an exam | [[A10 Rating blend]] (blend with the user's target) |
| Question difficulty | [[A14 Question picker]] ("just hard enough") |

## Runs and storage
| | |
|---|---|
| **Runs when** | an exam is created or edited; an attempt is submitted |
| **Reads** | Question, AnswerLog, Exam (target level, felt level) |
| **Writes (where the result lives)** | Exam (level, `star_value`), Question difficulty |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart LR
    Q[Questions] --> QD[1 · Difficulty per question]
    QD --> AG[2 · Exam difficulty = weighted mean + length factor]
    AG --> LV[3 · Map to 1–5]
    UT[User target level] --> BL[4 · A10 blend]
    LV --> BL
    BL --> SV[5 · star_value]
    SV --> EX[Exam taken] --> FE[6 · Felt level + answers update question difficulty]
```
1. **Per question** difficulty 0–1: if the question has ≥ `MIN_ANSWERS_P` answers, use `1 − p` (share wrong); otherwise estimate from source asset difficulty × type weight (essay > short answer > fill-in > multiple choice > true/false).
2. **Exam difficulty** = mean question difficulty × `(1 + LENGTH_FACTOR × log(question count / 10))` × `(1 + TIME_FACTOR)` when time-limited.
3. **1–5 level** by fixed cut points 0.2 / 0.4 / 0.6 / 0.8 (proposal).
4. **Blend** with the user's target level ([[A10 Rating blend]]).
5. **Star value** = `EXAM_BASE × level × question_count / 10`; earned stars = `star_value × score%` ([[A15 Star rewards]]).
6. **After the exam**: the felt level and the answers update question difficulties (Elo step in [[A08 Weak-point detection]]), so the next exam from the same questions is rated better.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| type weights | TF 0.6, MCQ 0.8, fill 1.0, short 1.2, essay 1.5 | |
| `MIN_ANSWERS_P` | 10 | answers before trusting p |
| `LENGTH_FACTOR`, `TIME_FACTOR` | 0.15, 0.1 | |
| `EXAM_BASE` | 3 | stars per level per 10 questions |

## Confidence score
Share of questions whose difficulty comes from real answer data (p-values) rather than estimates, × the confidence of the source-asset measurements.

## AI check
AI receives the questions and the computed level and gives its own level. Referee: after the exam, the level closer to the real score pattern (and the felt level) wins; wins are counted per confidence bucket ([[A17 AI referee]]).

## Connections
- Fed by: [[A07 Question generation]], [[A01 Asset measurement]], [[A16 Answer grading]], [[A08 Weak-point detection]], [[A10 Rating blend]].
- Feeds: [[A10 Rating blend]], [[A15 Star rewards]], [[A08 Weak-point detection]], [[A07 Question generation]], [[A14 Question picker]].

## Existing code
`src/exams/` (generation, grading, `topic_scores`, `score_percent`), `frontend/src/pages/exams/RewardCard.tsx` (today shows coins; becomes stars).

## Benchmark & tests
- Correlation between predicted exam difficulty and real average score across exams.
- Tests: adding harder questions never lowers the level; perfect score earns exactly `star_value`; 0 % earns 0.

## Limitations
- p-values depend on who answered (a strong group makes items look easy).
- Few users at first → mostly estimates.

## What the research says
- In classical test theory the **difficulty index p** is the share answering correctly (higher p = easier) and depends on the sample; IRT puts difficulty on the ability scale and is more sample-independent ([Questionmark](https://www.questionmark.com/?p=1055), [SAGE encyclopedia](https://methods.sagepub.com/ency/edvol/embed/sage-encyclopedia-of-educational-research-measurement-evaluation/chpt/difficulty-index), [Springer 2022](https://link.springer.com/article/10.1007/s41237-022-00169-9)).
