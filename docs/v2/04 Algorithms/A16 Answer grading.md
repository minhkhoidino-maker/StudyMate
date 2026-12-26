---
tags: [algorithm, Q2]
id: A16
status: approved
---
# A16 Answer grading (quiz, fill-in, comparison, essays)

> [!abstract] In one sentence
> Grade answers with rules first — exact match for objective questions, key-word coverage for short answers and comparison assets — and give every grade a confidence so AI can check it.

## Decided by the lead
- **Comparison** assets are used to grade essays and fill-in-the-blank: the **algorithm** compares the user's answer with the reference panel and scores it; **AI checks** ([[Asset]]).
- Answers to questions **made from flash cards** count like any other answer (a flash card itself is not answered — [[Asset]]).
- Every algorithm result goes through AI when available; AI's kept only if better ([[AI checking of algorithm results]]).

> [!check] Decided (2026-12-10)
> - Comparison asset: the **user marks one panel as the reference**; the other panels are graded against it.
> - Flash cards are **data assets**, not answered directly; questions made from them are graded like other questions (clarified 2026-12-10).

## Data in
| Data | From | Why |
|---|---|---|
| Question, reference answer, rubric | [[A07 Question generation]], quiz/comparison assets | what is right |
| User's answer + **Sure / Not sure / Don't know** + answer time | exam, [[A14 Question picker]] (Quiz game), unit quiz, cram drill, comparison asset | what to grade |

## Data out
| Output | Used by |
|---|---|
| Credit 0–1, which key words were missing, confidence | [[A08 Weak-point detection]], [[A15 Star rewards]], [[A18 Progress aggregation]], [[A09 Exam difficulty]] (p-values), [[A14 Question picker]] |
| Credit per answer, per asset | [[A01 Asset measurement]] (personal calibration) |
| Item history (share of right answers per question) | [[A07 Question generation]] (retire bad questions) |
| Graded answer + certainty + answer time | [[A21 Effort and luck checks]] (luck and rapid-guess checks) |

## Runs and storage
| | |
|---|---|
| **Runs when** | each answer is submitted (exam, Quiz game, unit quiz, cram drill, comparison asset) |
| **Reads** | Question (key, rubric), Attempt |
| **Writes (where the result lives)** | AnswerLog (credit, missing key words, confidence, certainty, answer time), Attempt score |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    A[Answer] --> T{Question type}
    T -- MCQ / true-false --> EX[Exact match after normalize]
    T -- fill-in --> ALT["Match any alternative answer"]
    T -- short answer / comparison --> KW[Key-word coverage + typo tolerance + negation + numbers]
    T -- essay --> RB[Rubric: coverage per criterion]
    EX --> C[Credit + confidence]
    ALT --> C
    KW --> C
    RB --> C
    C --> REF[A17 referee]
```
- **Normalize**: lower-case, remove accents, collapse spaces (existing `normalize`).
- **Coverage** = share of the reference's key words present in the answer, with fuzzy matching for typos ("algoritm" ≈ "algorithm"); a missing/extra negation ("không", "not") or a different number lowers credit.
- Coverage ≥ `FULL_COVERAGE` → full credit; ≤ `NO_COVERAGE` → no credit; between → partial credit (steps), with lower confidence.
- **Comparison asset**: each panel of the reference is graded as its own short answer; credit = average over panels.

## Parameters (existing values in `src/exams/grading.py`)
| Name | Value | Meaning |
|---|---|---|
| `FULL_COVERAGE` | 0.85 | full credit without AI |
| `NO_COVERAGE` | 0.2 | no credit without AI |
| `_FUZZY` | 0.82 | typo similarity |
| `RULE_CONFIDENCE` | 0.85 | confidence of a clear rule grade |
| `ESSAY_GAP` | 0.5 | AI credit this far from coverage → "check yourself" |

## Confidence score
Objective types: 1. Coverage grading: `RULE_CONFIDENCE` at the clear ends, falling toward 0.5 in the middle band.

## AI check
**Short answers, changed 2026-12-26**: code grades only the exact reference answer and AI grades every other one, because key words gave full marks to an answer that swapped TCP and UDP. Without AI: key-word share, marked "check yourself". The rest of this section still holds for Comparison assets.

**Change from today**: today AI only judges the *unclear* middle band. Since 2026-12-11 only low-confidence results go to AI ([[Decisions 2026-12-11]] D7), so clear cases stay with the rules; the referee keeps the rule grade unless AI disagrees **and** gives a reason that points to words actually in the answer (e.g. a synonym of a missing key word). Disagreements on objective questions (MCQ, true/false) always keep the rule grade ([[A17 AI referee]]).

## Connections
- Fed by: [[A07 Question generation]], [[A14 Question picker]], exams.
- Feeds: [[A08 Weak-point detection]], [[A15 Star rewards]], [[A09 Exam difficulty]], [[A18 Progress aggregation]], [[A01 Asset measurement]], [[A07 Question generation]], [[A14 Question picker]], [[A21 Effort and luck checks]].

## Existing code
`src/exams/grading.py` (`normalize`, `grade_objective`, `key_words`, `coverage`, `rule_grade`, rubrics, certainty matrix, streaks), prompts `grade_short_answer.md`, `recheck_answer.md`; disputes in `frontend/src/pages/exams/DisputeCard.tsx` stay ([[Exam module]]).

## Benchmark & tests
- 300 human-graded short answers (VI + EN): agreement (Cohen's kappa) of rules alone, AI alone, rules + referee.
- Tests: reversed meaning with the same words gets low credit; typo still counts; numbers must match.

## Limitations
- Key-word overlap can be fooled by an answer that uses the right words with the wrong meaning; correct answers in different words get too little credit.

## What the research says
- In short-answer grading, **lexical overlap** is a strong baseline that was hard to beat (SemEval-2013); its known failure is answers that overlap in words but reverse the meaning, or are correct in other words ([Padó 2016](https://preview.aclanthology.org/fix_video/W16-6324.pdf), [Roy et al. 2016](https://aclanthology.org/C16-1206/), [LLM short-answer scoring 2025](https://arxiv.org/pdf/2609.06315)).
