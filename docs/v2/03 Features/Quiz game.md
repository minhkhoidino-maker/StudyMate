---
tags: [plan, feature, Q2]
aliases: [Continuous questions]
---
# Quiz game

> [!info] Name
> "Quiz game" is a working name. Mind map: "ask continuously, through experience" (hỏi liên tục bằng trải nghiệm). Final name decided on the answer sheet: **"Luyện liên tục" (Endless Quiz)**.

Source: mind map *Analyze + Supplement* + your answers (2026-12-10). Part of [[Q2 Teaching]]. Algorithm: [[A14 Question picker]].

## What it is
A **game-like** feature: the user keeps learning by being **asked questions continuously, until they leave**. Questions come from their Books, assets, …

## How a session goes
```mermaid
flowchart LR
    S[Choose: one Book or all Books] --> Q[Next question]
    Q --> A[Answer]
    A --> F[Right / wrong + correct answer]
    F --> U[Mastery, stars, Daily updated]
    U --> L{Leave?}
    L -- no --> Q
    L -- yes --> R[Quiz record saved per Course]
```
1. The user chooses **random questions from all Books** or **one specific Book**.
2. Each next question is chosen by [[A14 Question picker]]: weak topics first ([[A08 Weak-point detection]]), questions about to be forgotten, difficulty that fits, no quick repeats; in "all Books" mode, subjects are mixed.
3. Each answer is graded ([[A16 Answer grading]]), gives stars ([[A15 Star rewards]]) and counts in Daily progress ([[Q3 Progress]]).
4. When the user leaves, results are saved as a **quiz record under the Course** where the Book is (score, questions, date — shown like an exam result). In random mode, each question's result goes to **its own Course**.
5. Wrong answers can also become Quiz / Flash card assets in the related Book ([[Exam module]]).

## Questions
From [[A07 Question generation]]: reused quiz and flash-card assets, cloze, definition, true/false and multiple-choice questions made from the user's assets.

> [!check] Decided (2026-12-10)
> **Sessions of 15 questions.** Each session is made by the algorithms with AI help. **While the user answers, the next session is prepared**, shown by a **progress bar**. If the user finishes before it is ready, the progress bar stays on screen; the bar also has a **default time of 30 seconds**, so there is always a short prep time between sessions. Details: [[A14 Question picker]].

- If a Book has **fewer than 15 usable questions**, the session is simply **shorter** (decided 2026-12-10).
- Quiz game answers **count toward exam readiness** per Course (decided 2026-12-10).

- **Spaced repetition outside the game**: questions that are due come back as a **short daily review mission** in the schedule, even if the user doesn't open the game — **only for Books the user chose to schedule** (decided 2026-12-10; [[A14 Question picker]], [[A05 Scheduling]]).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> - **Name**: **"Luyện liên tục" (Endless Quiz)**.
> - **Game feel**: no lives and no penalty (it is learning, not an exam); a per-question timer is optional and **off by default**; an extra **"3 wrong answers and it stops"** mode reuses today's exam survival practice (without a best streak, which is removed); a **summary card** after each 15-question session.

## Open for the executing Claude to propose
- Nothing left here (answer sheet).
