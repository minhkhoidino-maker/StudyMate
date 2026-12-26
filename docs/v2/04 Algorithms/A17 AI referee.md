---
tags: [algorithm, ai, rules]
id: A17
status: approved
---
# A17 AI referee (deciding when AI's result is better)

> [!abstract] In one sentence
> For every algorithm result, ask AI for its version, then decide with **measurable checks** — not with AI's own opinion — whether to keep the algorithm's result or AI's, and log both so we learn, per algorithm and per confidence level, when AI really helps.

Rule description: [[AI checking of algorithm results]].

## Decided by the lead
- When AI is available, algorithm results **with low confidence** go through AI for checking or a better result ([[AI checking of algorithm results]]). *Changed from "every result" on 2026-12-11 ([[Decisions 2026-12-11]] D7).*
- Keep the algorithm's result **unless the measurements say AI's is better**; **log both results and scores** ([[AI checking of algorithm results]]).
- AI unavailable → algorithm result alone, with its confidence ([[AI checking of algorithm results]]).
- Every algorithm needs a confidence score and **measurements of when AI gives the better result** ([[Global rules]]).
- Scores and decisions are **hidden from the user**, only logged ([[AI checking of algorithm results]]).

## Data in
| Data | From | Why |
|---|---|---|
| Algorithm input, result, confidence (+ quality numbers, `gave_up`, `unlinked` flags) | every algorithm, e.g. [[A01 Asset measurement]], [[A02 Organize and connect]], [[A03 OCR and image understanding]], [[A06 Task understanding]], [[A19 Chat context retrieval]] | what to check |
| AI's result (+ its reason) | AI provider | the challenger |
| Algorithm-specific verifier (hard checks + quality metric) | defined in each algorithm note | the measurement |
| "AI win rate" table per algorithm × confidence bucket | its own log + benchmark | prior knowledge of when AI helps |

## Data out
| Output | Used by |
|---|---|
| The kept result | the calling algorithm |
| Log row: algorithm, input hash, both results, both scores, verifier metrics, decision, AI cost/time | benchmarks, the win-rate table (step 6), AI usage page (existing SET-05 logs) |

## Runs and storage
| | |
|---|---|
| **Runs when** | an algorithm result has confidence below the AI threshold, AI is available and No-AI is off |
| **Reads** | the algorithm's input, result and confidence |
| **Writes (where the result lives)** | RefereeLog; the kept result goes back into the caller's own table |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    R[Algorithm result + confidence] --> AV{AI available?}
    AV -- no --> KEEP[Keep algorithm result]
    AV -- yes --> ASK[1 · Ask AI: same input + algorithm result]
    ASK --> SAME{2 · Same result?}
    SAME -- yes --> KEEP2[Keep, mark 'confirmed']
    SAME -- no --> HARD{3 · AI result passes hard checks?}
    HARD -- no --> KEEP3[Keep algorithm]
    HARD -- yes --> MET{4 · Verifier metric better by ≥ MARGIN?}
    MET -- no --> KEEP4[Keep algorithm]
    MET -- yes --> USE[Use AI result]
    KEEP2 --> LOG[5 · Log both]
    KEEP3 --> LOG
    KEEP4 --> LOG
    USE --> LOG
    LOG --> WR[6 · Update win-rate table]
```
1. **Ask AI** with the same input the algorithm had plus the algorithm's result, asking for a corrected or better result and a short reason. Prompt files go in `src/ai/prompts/` like today's.
2. **Same result** (within tolerance) → keep, and mark the result "confirmed by AI".
3. **Hard checks**: AI's result must pass the same validity rules the algorithm's result must pass (examples: planner invariants for [[A05 Scheduling]]; `checks.py` for [[A07 Question generation]]; numbers unchanged for [[A03 OCR and image understanding]]; content unchanged for [[A02 Organize and connect]]).
4. **Verifier metric**: an objective quality number defined per algorithm (crossings/overlaps, real-word share, shortfall, support ratio, …). AI wins only if it is better by `MARGIN`. When an algorithm has **no immediate metric** (e.g. [[A01 Asset measurement]], [[A09 Exam difficulty]]), keep the algorithm's result now, store AI's as a *shadow* result, and score both later against real user data.
5. **Log** everything (hidden from the user).
6. **Win-rate table**: for each algorithm and confidence bucket (0–0.2, …, 0.8–1), the share of cases where AI won. This is the required "measurement of when AI gives the better result". If AI almost never wins above some confidence, the benchmark report says so (it could later justify skipping AI there — that would be your decision, since your rule today is "every result").

**Comparing two results with AI as judge** (only where no metric exists, e.g. wording quality): ask twice with the two results in swapped order and accept only if both runs agree.

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `MARGIN` | 5 % relative | how much better AI must be |
| tolerance for "same" | per algorithm | e.g. ±0.5 level, ±10 % minutes |
| confidence buckets | 5 | win-rate table |
| `AI_TIMEOUT` | 20 s | after this, keep the algorithm result and log a timeout |

## Confidence score
The referee's own confidence: 1 when the verifier metric decided; lower when it fell back to shadow mode or to AI-as-judge agreement.

## Connections
Called by every algorithm: [[A01 Asset measurement]], [[A02 Organize and connect]], [[A03 OCR and image understanding]], [[A04 Star milestones]], [[A05 Scheduling]], [[A06 Task understanding]], [[A07 Question generation]], [[A08 Weak-point detection]], [[A09 Exam difficulty]], [[A10 Rating blend]], [[A12 Lecture pattern]], [[A13 File to Book conversion]], [[A14 Question picker]], [[A16 Answer grading]], [[A18 Progress aggregation]], [[A19 Chat context retrieval]], [[A20 Butler commands]], [[A21 Effort and luck checks]].

## Existing code
The pattern already exists in pieces: `src/exams/grading.py` (`RULE_CONFIDENCE`, AI only for unclear answers), `src/orchestrator/level.py` (code signals first, AI only when unsure, `MIN_GUESS_CONFIDENCE`), `src/exams/checks.py` (checks every AI question), `src/ai/fallback.py` and `src/ai/stub.py` (no-AI path), AI usage logs (`AiUsageLogRow`, SET-05).

## Benchmark & tests
- Per algorithm: accuracy of algorithm alone, AI alone, referee — on the labelled sets each algorithm note defines; AI cost and delay per result.
- Tests: AI unavailable → algorithm result returned unchanged; AI result failing a hard check is never used; logs contain both results; nothing about the decision reaches the user's screen.

## Limitations
- Cost and delay: "every result" means many AI calls; caching by input hash is needed.
- When no metric exists, the decision waits for real data (shadow mode).

## What the research says
- **Selective prediction**: a model answers only when its confidence is above a threshold chosen on held-out data, ideally with an error-rate bound; thresholds tuned on one split must be checked on another ([Angelopoulos & Bates, conformal prediction tutorial](https://arxiv.org/pdf/2107.07511), [Calibrated selective classification](https://arxiv.org/pdf/2208.12084)).
- **LLM-as-a-judge** has position bias, strongest when two answers are close in quality; test with swapped order and repeated runs ([Judging the Judges, arXiv 2406.07791](https://arxiv.org/html/2406.07791v9)).
