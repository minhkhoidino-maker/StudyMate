---
tags: [plan, rules, ai]
---
# AI checking of algorithm results

Decided by the lead (2026-12-10). Part of [[Global rules]]. Proposed mechanism: [[A17 AI referee]].

## Rule
- **When AI is available**, algorithm results **with low confidence** are sent to AI for checking or a better result (changed from *every* result on 2026-12-11, [[Decisions 2026-12-11]] D7).
- The app **keeps the algorithm's result unless the measurements say AI's result is better.**
- **Both results and both scores are logged.**
- **When AI is not available** (no key, quota used up), the algorithm's result is used alone, with its confidence score.
- Confidence scores and which result was kept are **hidden from the user** and only **logged**, for benchmarks and testing.

## No-AI mode (decided 2026-12-10)
A **switch** turns AI off on purpose (not only when there is no key or quota). With it on, every algorithm returns its own result, the **butler is off** (greyed out "Needs AI", [[Decisions 2026-12-11]] D10), and every page still works. It is the live proof for the teacher that the project is algorithm-based.

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> **Features that only AI can do** stay **visible but greyed out** with "Needs AI" when No-AI mode is on: web course with no file, refine asset, lecture text and AI-column explanations, guided-solving hints, reading a photo of a handwritten exam answer. A lecture is still **ordered by the algorithm** from existing assets; it only writes nothing new. The butler (commands and summaries) is off without AI ([[Decisions 2026-12-11]] D10).

## What every algorithm must provide
- [ ] A **confidence score** for each result.
- [ ] **Measurements of when AI gives the better result**: how the two results are compared, and the rule that decides which one is kept.
- [ ] A benchmark and test cases proving the above ([[AI instruction]]).

## How "better" is measured, per algorithm (proposals)
| Algorithm | Hard checks AI's result must pass | Quality measurement that decides |
|---|---|---|
| [[A01 Asset measurement]] | values in range | later: closer to the user's real time and accuracy (shadow mode) |
| [[A02 Organize and connect]] | no content changed, no user arrow removed | fewer crossings/overlaps |
| [[A03 OCR and image understanding]] | numbers and formulas unchanged | higher share of real words |
| [[A04 Star milestones]] | thresholds increasing | personas ordered correctly |
| [[A05 Scheduling]] | all planner invariants | less shortfall; deadlines met with fewer / milder rules broken |
| [[A06 Task understanding]] | names an existing Book/asset | later: user keeps the link |
| [[A07 Question generation]] | `checks.py` + reword check | passes support check with higher support |
| [[A08 Weak-point detection]] | agrees with the direction of the evidence | later: next answers confirm it |
| [[A09 Exam difficulty]] | level 1–5 | later: closer to real scores and felt level |
| [[A10 Rating blend]] | — | weights that predict real time/scores better on the benchmark |
| [[A12 Lecture pattern]] | protected assets untouched; key terms kept | fewer broken prerequisites |
| [[A13 File to Book conversion]] | no text lost, sizes in range | format checks pass |
| [[A14 Question picker]] | — (checked per session) | better replay on logged answers |
| [[A16 Answer grading]] | objective questions keep the rule grade | AI's reason points to words really in the answer |
| [[A18 Progress aggregation]] | exact counts not sent | — |
| [[A19 Chat context retrieval]] | citations point to retrieved passages | answer cites the passage that holds it |
| [[A20 Butler commands]] | only catalogue actions, real targets, dry run passes; description mentions every action | plan accepted unchanged by the user |
| [[A21 Effort and luck checks]] | only borderline "random junk" cases | AI verdict kept only where the algorithm was unsure |

"Later" means the referee stores AI's result in **shadow mode** and scores both when real user data arrives; the counts give the "when is AI better" table ([[A17 AI referee]]).

> [!check] Decided (2026-12-10)
> - **Quiz game**: questions are made in sessions of 15 with AI help; the next session is prepared while the user answers, with a progress bar and 30 s prep time ([[A14 Question picker]]).
> - **Exact counts** in progress skip the AI check ([[A18 Progress aggregation]]).
> - **Exam photo of a handwritten answer** stays **AI only** — an approved exception to "algorithm first" ([[Exam module]]).
