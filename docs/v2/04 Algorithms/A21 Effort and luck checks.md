---
tags: [algorithm, Q3]
id: A21
status: approved
---
# A21 Effort and luck checks (real work vs farming, knowledge vs luck)

> [!abstract] In one sentence
> Before giving stars or counting an answer toward mastery, check whether the student really did the work (a real asset, a real answer) or only farmed stars or got lucky.

## Decided by the lead (2026-12-10)
- **Stars are effort and are never taken back**, so "the algorithms must know which is the real asset or just a fake asset to earn stars" ([[Star]]).
- **Asset stars are given at once if the checks pass** (no pending stars).
- Checks before giving asset stars: **random junk**, **copy of the user's own asset**, **big paste in seconds**, **gibberish**, **made by AI / cut from a file** (fewer stars).
- **Every question** (exams, Quiz game, unit quizzes, cram drills) has **Sure / Not sure / Don't know**.
- A right answer that may be **luck** → **smaller mastery credit**, **asked again later** in other words, **fewer stars**.
- **Rapid guesses** (answers much faster than normal) → **not counted in mastery**.
- **"Don't know"** → counts **like wrong, without penalty**: no stars, schedules a review.
- Flash cards are data assets and are not answered directly ([[Asset]]).

## Data in
| Data | From | Why |
|---|---|---|
| Asset content and its measurement | [[Asset]], [[A01 Asset measurement]] | size, real words |
| Edit events: how much content was added, how fast, pasted or typed | asset editor | big paste in seconds |
| The user's other assets | database | copy of own asset |
| Book / Course topic (key terms) | [[A02 Organize and connect]] extractor | random junk (unrelated content) |
| Who made the content: user / AI / butler / file conversion | asset `created_by` | fewer stars for machine-made content |
| Answer, Sure / Not sure / Don't know, answer time | [[A16 Answer grading]] | luck and rapid-guess checks |
| The question's normal answer time; the user's ability vs question difficulty | answer log, [[A08 Weak-point detection]] | "too fast", "above the user's level" |

## Data out
| Output | Used by |
|---|---|
| `effort_factor` 0–1 for an asset (0 = fake) | [[A15 Star rewards]] |
| Per answer: `rapid_guess`, `maybe_luck`, `dont_know` flags and a credit weight | [[A08 Weak-point detection]], [[A15 Star rewards]], [[A14 Question picker]] (ask again later) |

## Runs and storage
| | |
|---|---|
| **Runs when** | an asset is saved (before its stars); each graded answer (before mastery and stars) |
| **Reads** | Asset, AssetVersion (edit speed), the user's other assets, AnswerLog, TopicMastery |
| **Writes (where the result lives)** | `effort_factor` on the StarEvent; flags on AnswerLog |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Part 1 — Is the asset real?
```mermaid
flowchart TD
    A[Asset created or grown] --> J{Gibberish or random junk?}
    J -- yes --> Z[No stars]
    J -- no --> C{Copy of own asset?}
    C -- yes --> Z
    C -- no --> P{Big paste in seconds?}
    P -- yes --> F1[Fewer stars]
    P -- no --> M{Made by AI or from a file?}
    M -- yes --> F2[Fewer stars]
    M -- no --> FULL[Full stars by measurement]
```
| Check | How (proposal) | Result |
|---|---|---|
| **Gibberish** | share of real words (VI syllable list + EN word list, as in [[A03 OCR and image understanding]]) below `REAL_WORD_MIN`; long runs of the same character; "lorem ipsum" | no stars |
| **Random junk** | real words, but no sense for this Book: very low key-term overlap with the Book/Course topic and with its neighbours, or sentences repeated over and over | no stars |
| **Copy of own asset** | near-duplicate of another asset of the user (word shingles + Jaccard / MinHash similarity ≥ `DUP_MIN`). Copying to another Book is allowed, but earns no new stars | no stars |
| **Big paste in seconds** | content added faster than `TYPE_SPEED_MAX` characters per minute (e.g. 2,000 words in 5 seconds) | stars × `PASTE_FACTOR` |
| **Made by AI / from a file** | `created_by` is AI, butler, lecture gap-filling or file conversion | stars × `MACHINE_FACTOR` |

`effort_factor` = product of the factors (0 when a "no stars" check fails). Stars for the asset = [[A15 Star rewards]] formula × `effort_factor`.

## Part 2 — Is the answer knowledge or luck?
```mermaid
flowchart TD
    A[Answer] --> DK{Don't know?}
    DK -- yes --> W[Counts like wrong, no penalty, review scheduled]
    DK -- no --> RG{Much faster than normal?}
    RG -- yes --> X[Rapid guess: not counted in mastery, no stars]
    RG -- no --> R{Right?}
    R -- no --> WR[Wrong: normal update]
    R -- yes --> L{Not sure, or far above the user's level, or a high-chance type?}
    L -- yes --> ML[Maybe luck: smaller credit, fewer stars, ask again later]
    L -- no --> OK[Full credit]
```
| Signal | How (proposal) |
|---|---|
| **Rapid guess** | answer time < `RAPID_SHARE` × the question's usual answer time (median over users; from the question length when there is no data), capped at `RAPID_MAX_S` |
| **Not sure** | the student's own choice |
| **Above the user's level** | expected success from [[A08 Weak-point detection]] (Elo) below `LUCK_P` while the answer is right |
| **High-chance type** | true/false (50 % by chance), 4-option multiple choice (25 %) weigh luck more than typed answers |
| **Confirm later** | a "maybe luck" answer puts the same idea into the spaced-repetition queue sooner, as a **different** question (other type or wording) ([[A14 Question picker]], [[A07 Question generation]]); a second right answer removes the doubt |

Credit weights (proposal): sure + right = 1.0; not sure + right = 0.5; maybe-luck flags = 0.5 (not stacked below 0.3); rapid guess = 0 (ignored); don't know = counts as 0 credit with no extra penalty.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `REAL_WORD_MIN` | 0.6 | real-word share below this = gibberish |
| `DUP_MIN` | 0.85 | similarity for "copy of own asset" |
| `TYPE_SPEED_MAX` | 600 chars/min | faster than this = pasted |
| `PASTE_FACTOR`, `MACHINE_FACTOR` | 0.3, 0.3 | star multipliers |
| `RAPID_SHARE`, `RAPID_MAX_S` | 0.2, 10 s | rapid-guess threshold |
| `LUCK_P` | 0.3 | expected success below this + right answer = maybe luck |

## Confidence score
For assets: high when the checks agree; a borderline paste or similarity near the threshold lowers it. For answers: the confidence of the expected-success estimate (more answers on the topic → more sure).

## AI check
AI may judge "random junk" in borderline cases (is this text meaningful for this Book?); the referee keeps AI's verdict only for cases the algorithm marked uncertain ([[A17 AI referee]]). Rapid-guess and luck checks are numeric and not sent to AI.

## Connections
- Fed by: [[A01 Asset measurement]], [[A16 Answer grading]], [[A08 Weak-point detection]], [[A02 Organize and connect]].
- Feeds: [[A15 Star rewards]], [[A08 Weak-point detection]], [[A14 Question picker]].

## Existing code
Exams already have an optional "sure or guess" mark and a certainty matrix (EXM-19, `certainty_matrix` in `src/exams/grading.py`); `MIN_ANSWERED` anti-farming in `src/progress/rewards.py`.

## Benchmark & tests
- Seed fake assets (gibberish, copies, pasted text, junk) among real ones: precision/recall of each check.
- On answer logs: do "maybe luck" answers really fail more often on the follow-up question than "sure" answers?
- Tests: duplicate copied to another Book earns 0 new stars; a pasted 2,000-word asset earns reduced stars; a rapid guess never changes mastery; "Don't know" schedules a review.

## Limitations
- A student can still type slowly or paraphrase to look real; checks raise the cost of farming, they cannot make it impossible.
- Answer-time thresholds misclassify some answers (fast readers, slow guessers).

## What the research says
- **Certainty-based marking** (Gardner-Medwin, as used in Moodle): students give certainty 1–3; right answers earn 1/2/3, wrong ones cost 0/−2/−6, which discourages confident guessing and rewards calibration ([Moodle docs](https://docs.moodle.org/502/en/Using_certainty-based_marking)).
- **Rapid guessing** is detected with response-time thresholds (e.g. 10 % of the item's mean time, later work suggests 20–30 %), summarized as response-time effort; thresholds always misclassify some answers ([Rios & Deng 2021](https://link.springer.com/content/pdf/10.1186/s40536-021-00100-w.pdf), [Frontiers 2023](https://www.frontiersin.org/articles/10.3389/feduc.2023.1127644)).
- **"Don't know" options** change who guesses more than they simply cut guessing; evidence is small and mixed ([Ravesloot et al.](https://link.springer.com/content/pdf/10.1007/s10459-015-9604-2.pdf), [ETS](https://www.ets.org/aera-ncme-conference/transcript/aera-ncme-teresa-ober.html)).
