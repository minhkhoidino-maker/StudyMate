---
tags: [plan, feature, Q2]
---
# Exam module

> [!quote]- Your original draft text (kept as you wrote it)
> This is a module already made inside the project but not yet completed, its recent purpose was to take data from file from the library and make question out of this.
> With other data from [[Measurements]], [[Star]],... its can create a more profound question base on not just file but from student's knowledge of that field.

## What changes
| Today | New |
|---|---|
| Questions made from **Library files** | Questions made from **Books and assets** (Library removed — [[Removed features]]) |
| AI generates first; the rule builder is only a fallback | **Algorithm generates first**, AI refines ([[A07 Question generation]]) |
| Exam gives **coins** | Exam gives **stars**: harder exam = more stars, scaled by the score ([[A09 Exam difficulty]], [[A15 Star rewards]]) |
| Weak topics shown on the Dashboard only (EXM-12 note: "not the planner") | Weak topics → **review sessions in the plan** + **quiz/flash-card assets** ([[A08 Weak-point detection]]) |
| Questions from files only | Questions **personalized from the student's knowledge** (mastery, past answers) — your original sentence |

## Sources of an exam
An exam can be made from: **one Book**, **several Books** (also across Courses), **a whole Course**, or **selected assets**.

## Difficulty and stars
- Each exam has a **difficulty in stars** (1–5), computed from its questions ([[A09 Exam difficulty]]).
- The user rates it twice: a **target level** when creating it and a **felt level** after; both are blended with the algorithm ([[A10 Rating blend]], [[Measurements]]).
- Stars earned = the exam's star value × score % ([[A15 Star rewards]]).

## Weak points and reminders
Whatever the user gets wrong or is weak at is found by [[A08 Weak-point detection]] and the user is reminded by:
1. **a review session** added to the plan ([[A05 Scheduling]]);
2. **a Quiz / Flash card asset** made from the wrong answers, placed in the related Book ([[Asset]]).

## Personalized exams
Using the data from [[Measurements]], [[Star]] and the answer history, the exam builder can (proposal, following your original note):
- give more questions on weak topics ([[A08 Weak-point detection]]);
- match question difficulty to the user's level and the target level ([[A09 Exam difficulty]]);
- include questions the user got wrong before (today's EXM-11 retry and EXM-20 weak-topic exam already do parts of this).

## Kept from today (adapted to Books)
Checked in `docs/old-v1/use-cases-old-v1.md` (2026-12-10): source choice, options (5–50 questions, types, difficulty, time limit), review/edit questions, write own questions, take/resume, auto-grade, short-answer grading rules-first, review mistakes, retry wrong answers, history, practice mode, report a wrong answer (**disputes**), real exam from verified questions, sure-or-guess (**certainty**), weak-topic exam, open the source sentence (**cross-references** — now pointing to assets/Books), ask why, survival practice, essay questions with **rubrics**, photo of a handwritten answer.

> [!check] Decided (2026-12-10)
> - **Photo of a handwritten answer** (EXM-25) **stays AI only** — an approved exception to "algorithm first" (handwriting is too hard for local OCR).
> - The **best streak** in survival practice is **removed** ([[Removed features]]).

## More decisions (2026-12-10)
- Exam options **keep both** scales: today's question difficulty (easy / medium / hard / mixed) **and** the 1–5 target level. The form **blocks contradicting choices** (e.g. target level 5 with only easy questions).
- **Exam readiness per Course** (Dashboard) counts **all** answers: exams, Quiz game, unit quizzes, cram drills.

## Algorithms used
[[A07 Question generation]] · [[A09 Exam difficulty]] · [[A10 Rating blend]] · [[A16 Answer grading]] · [[A08 Weak-point detection]] · [[A15 Star rewards]] · [[A17 AI referee]]

## Existing code
`src/exams/` (`service.py`, `fallback.py`, `checks.py`, `grading.py`, `mastery.py`), `frontend/src/pages/exams/`, prompts `generate_questions.md`, `grade_short_answer.md`, `recheck_answer.md`, `reword_questions.md`, `explain_why.md`, `parse_exam.md`. Reuse before rewriting.
