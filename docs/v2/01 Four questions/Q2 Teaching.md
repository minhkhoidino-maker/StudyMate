---
tags: [plan, Q2]
---
# Q2. How can the algorithms teach/guide a student based on the information from Q1?

> [!note] Your original text
> The note's first sentence was unfinished; you asked to treat it as a mistake. The question itself comes from [[Overall description]].

Input: everything collected in [[Q1 Information]]. Output: measurements, questions, schedules, lectures — and the data [[Q3 Progress]] accumulates.
Source: mind map node *Analyze + Supplement (Phân tích + Bổ sung)* ([[Draft mind map (transcription)#1.2 Analyze + Supplement (Phân tích + Bổ sung)]]).

```mermaid
flowchart LR
    IN[Q1 data: Books, assets, tasks, answers] --> M[1 · Measure]
    M --> QS[2 · Questions]
    M --> SC[3 · Schedule]
    M --> T[4 · Teach]
    QS --> WK[5 · Weak points]
    WK --> SC
    WK --> QS
    WK --> T
    SC --> OUT[Q3 progress]
    QS --> OUT
```

## 1. Measure every asset and exam
Four values, in order: **length → difficulty → complexity → completion time** — "find an algorithm to measure and evaluate them".
- [[A01 Asset measurement]] (assets), [[A09 Exam difficulty]] (exams), blended with the user's 5-level rating by [[A10 Rating blend]] ([[Measurements]]).
- Foundation data for [[Star]], [[Scheduling algorithm]] and [[Exam module]].

## 2. Questions that check mastery
- When a document is added, an algorithm generates questions that evaluate how well the user masters the knowledge; AI refines them ([[A07 Question generation]]).
- They feed **personalized exams** ([[Exam module]]) and the **[[Quiz game]]** (asking continuously, [[A14 Question picker]]).
- Answers are graded by rules first ([[A16 Answer grading]]).

## 3. Schedule
Tasks, Books and the user's results feed the planner ([[Scheduling algorithm]], [[A05 Scheduling]]). Tasks are linked to Books by [[A06 Task understanding]] ([[Task and Book link]]).

## 4. Teach
- [[Lecture]]: a personalized lecture built from the user's assets ([[A12 Lecture pattern]]).
- [[Chat module]]: the user attaches an asset or Book to ask about a method in it ([[A19 Chat context retrieval]]).
- Organizing the Book itself teaches structure ([[A02 Organize and connect]]).

## 5. Weak points
Wherever the user is wrong or weak, [[A08 Weak-point detection]] finds it; the app **schedules a review** and **makes a quiz asset** ([[Exam module]]); the Quiz game and lectures focus on it.

## Rule for every algorithm here
Algorithm first; AI checks low-confidence results when available ([[Decisions 2026-12-11]] D7); confidence score; benchmark and tests ([[Global rules]], [[A17 AI referee]]). The full picture of data between these algorithms: [[Data flow map]].
