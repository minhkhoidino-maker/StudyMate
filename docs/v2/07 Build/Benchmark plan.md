---
tags: [plan, proposal, testing]
status: proposed
---
# Benchmark plan (proposal)

Your rule: *each completed function/feature/module/algorithm needs a benchmark along with the detailed limitations and must be proved with test cases* ([[AI instruction]]). This note collects, in one place, the test data and measurements every algorithm note asks for, so they can be prepared once and reused.

## Test data to prepare
| Data set | Size (proposal) | Used by |
|---|---|---|
| Real course files (VI + EN, several subjects) with a human split into assets | 30 files | [[A13 File to Book conversion]], [[A01 Asset measurement]] |
| Assets with real study time and student difficulty ratings (1–5) | 50–100 assets | [[A01 Asset measurement]], [[A10 Rating blend]] |
| Images by type (printed VI/EN, handwriting, tables, diagrams, charts, photos) with correct text | 30 per type | [[A03 OCR and image understanding]] |
| Books with arrows drawn by a student | 10 Books | [[A02 Organize and connect]], [[A12 Lecture pattern]] |
| Task descriptions with the correct Book/asset | 100 tasks | [[A06 Task understanding]] |
| Generated questions rated by people (clear / correct / useful) | 200 questions | [[A07 Question generation]] |
| Short answers graded by people | 300 answers | [[A16 Answer grading]] |
| Answer logs (from the app or simulated learners) | as many as possible | [[A08 Weak-point detection]], [[A09 Exam difficulty]], [[A14 Question picker]] |
| Questions about attached Books with the passage that answers them | 50 questions | [[A19 Chat context retrieval]] |
| Real butler commands (VI + EN) with the intended actions | 200 commands | [[A20 Butler commands]] |
| Seeded fake assets (gibberish, copies, pastes, junk) among real ones | 100 assets | [[A21 Effort and luck checks]] |
| Simulated personas (light / normal / focused / cramming / farming) over 30 days | 5 personas | [[A15 Star rewards]], [[A04 Star milestones]], [[A05 Scheduling]] |

> [!note] Privacy
> Real student data in test sets should be anonymized and kept out of the repository unless the team agrees (follow `AGENTS.md`).

## What is measured
| Algorithm | Main measurement | Compared against |
|---|---|---|
| [[A01 Asset measurement]] | error in minutes; rank correlation of difficulty | constant baseline (average time) |
| [[A02 Organize and connect]] | crossings, overlaps, time; arrow precision/recall | random layout; no suggested arrows |
| [[A03 OCR and image understanding]] | character/word error rate; correct give-ups | AI-only reading (today) |
| [[A04 Star milestones]] | personas land in the expected label | your example thresholds |
| [[A05 Scheduling]] | the 10 existing invariants + new rules; shortfall; deadlines met with the least rule breaking over 4 simulated weeks | today's planner |
| [[A06 Task understanding]] | link precision/recall; effort error | today's `DEFAULT_HOURS` |
| [[A07 Question generation]] | share rated clear/correct/useful; share passing checks | today's AI-first generation |
| [[A08 Weak-point detection]] | predicting the next answer (log-loss, AUC) | today's mean of last 10 (`mastery.py`) |
| [[A09 Exam difficulty]] | correlation with real average score | question count only |
| [[A10 Rating blend]] | which weights predict real time/scores best | user only; algorithm only |
| [[A12 Lecture pattern]] | students' preference; broken prerequisites | file order |
| [[A13 File to Book conversion]] | split boundary F1; format accuracy; no lost text | split by page |
| [[A14 Question picker]] | simulated mastery gain per question | random order |
| [[A15 Star rewards]] | persona ordering; farming persona does not win | flat stars per action |
| [[A16 Answer grading]] | agreement with people (Cohen's kappa) | today's rules + AI-for-unclear |
| [[A17 AI referee]] | accuracy of algorithm / AI / referee; AI cost and delay | always-algorithm; always-AI |
| [[A18 Progress aggregation]] | exact counts; timezone edge cases | — |
| [[A19 Chat context retrieval]] | recall@6 of the answering passage | today's library search |
| [[A20 Butler commands]] | intent and target accuracy; share of plans accepted unchanged | rules only |
| [[A21 Effort and luck checks]] | precision/recall on seeded fake assets; do 'maybe luck' answers fail the follow-up more often? | no checks |

## Evidence that students learn (decided 2026-12-10)
For the teacher, StudyMate measures its own effect:
| Evidence | How (proposal) | Data |
|---|---|---|
| **Before / after mastery** | mastery of a topic ([[A08 Weak-point detection]]) when the student starts studying it vs after its lessons/quizzes; reported per topic and per Course | answer log |
| **Algorithm vs AI report** | the [[A17 AI referee]] win-rate tables: per algorithm, how often AI's result was better, by confidence level | referee log |
| **Plan-kept rate** | share of planned missions really done, per week ([[A05 Scheduling]], [[A18 Progress aggregation]]) | session history |

No per-result explanation is shown to students (decided: keep the screens simple).

## Report format (one per algorithm)
1. What was measured and on which data set.
2. Results table (algorithm alone, AI alone, referee).
3. Win-rate of AI per confidence bucket ([[A17 AI referee]]).
4. Detailed limitations (cases where it fails, with examples).
5. Test cases added (names, what each proves).
