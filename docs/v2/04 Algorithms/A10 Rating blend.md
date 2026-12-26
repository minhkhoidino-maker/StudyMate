---
tags: [algorithm, Q3]
id: A10
status: approved
---
# A10 Rating blend (user's 5 levels + algorithm)

> [!abstract] In one sentence
> Combine what the user says ("this asset is level 4 hard") with what the algorithm measured, trusting the algorithm more when it is confident, and learning whether this user tends to rate higher or lower than the algorithm.

## Decided by the lead
- Two parameters: **user parameter** (5 levels, decided by the user) and **algorithm parameter** ([[Measurements]]).
- When they disagree, **blend both**; the executing Claude proposes the weights, benchmarks them and asks you ([[Measurements]]) — answered on the answer sheet, see below.
- Exams are rated by the user twice: target level before, felt level after ([[Measurements]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> Start with **1 : 1** (`W_USER` = `W_ALG_MAX` = 1); the algorithm's weight grows with its confidence; final weights come from the benchmark.

## Data in
| Data | From | Why |
|---|---|---|
| User level 1–5 for an asset/exam (hard and long) | asset / exam form | the user's view |
| Algorithm level 1–5 + confidence | [[A01 Asset measurement]], [[A09 Exam difficulty]] | the algorithm's view |
| History of this user's ratings vs algorithm | stored ratings | personal bias |

## Data out
| Output | Used by |
|---|---|
| Final difficulty level and length level (1–5, decimals kept internally) | [[A15 Star rewards]], [[A05 Scheduling]], [[A09 Exam difficulty]], asset/exam cards |
| User bias estimate | itself |

## Runs and storage
| | |
|---|---|
| **Runs when** | the user rates an asset or exam; A01 or A09 produce a new level |
| **Reads** | the user's rating, the algorithm's level + confidence, the user's bias |
| **Writes (where the result lives)** | blended level on Asset / Exam; per-user bias (EWMA) |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart LR
    U[User level] --> BC[1 · Remove user's usual bias]
    A[Algorithm level + confidence] --> W[2 · Weights]
    BC --> W
    W --> F[3 · Weighted average]
    F --> O[Final level]
    O -. later .-> B[4 · Update bias from the gap]
```
1. **Bias correction**: `U' = U − bias_user`, where `bias_user` is the running average of (user level − algorithm level) over assets where the algorithm was confident.
2. **Weights**: `w_user = W_USER` (fixed), `w_alg = W_ALG_MAX × confidence_alg`.
3. **Final** = `(w_user × U' + w_alg × A) / (w_user + w_alg)`; if the user gave no level, Final = A; if the algorithm has confidence 0, Final = U.
4. **Update bias** after each new rating (EWMA).

For exams: the **target** level is blended before the exam; the **felt** level after the exam updates the exam's difficulty (and question difficulties through [[A09 Exam difficulty]]).

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `W_USER` | 1.0 | weight of the user's level |
| `W_ALG_MAX` | 1.0 | algorithm weight at full confidence |
| `BIAS_ALPHA` | 0.1 | EWMA speed of bias |
| `BIAS_MIN_CONFIDENCE` | 0.6 | only learn bias from confident measurements |

## Confidence score
`(w_user + w_alg) / (W_USER + W_ALG_MAX)` — highest when both views exist and the algorithm is confident.

## AI check
AI does not rate here; it checks the algorithm's measurement in [[A01 Asset measurement]] / [[A09 Exam difficulty]]. The weights themselves are tuned in the benchmark, and AI may "help make parameters" ([[AI usage (API key)]]): AI-suggested weights are kept only if they predict real study time / scores better on the benchmark ([[A17 AI referee]]).

## Connections
- Fed by: [[A01 Asset measurement]], [[A09 Exam difficulty]].
- Feeds: [[A15 Star rewards]], [[A05 Scheduling]], [[A09 Exam difficulty]].

## Existing code
None.

## Benchmark & tests
- Which weights best predict real study time and real scores: algorithm only, user only, blends.
- Tests: user-only and algorithm-only edge cases; a constant +1 user bias is learned and removed.

## Limitations
- Users may rate to game stars (rate everything "5"); the bias correction and the algorithm weight limit this.

## What the research says
- The **Bayesian average** idea — blend a prior with observed data, the data's weight growing with how much you trust it — is the same pattern used here ([Wikipedia](https://en.wikipedia.com/wiki/Bayesian_average), [Algolia guide](https://www.algolia.com/doc/guides/solutions/ecommerce/relevance-optimization/tutorials/bayesian-average/)).
