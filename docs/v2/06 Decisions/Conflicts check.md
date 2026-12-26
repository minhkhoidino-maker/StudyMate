---
tags: [plan, review]
---
# Conflicts check

Places where two ideas in this description pulled against each other, and how each was settled (all decided by the user on 2026-12-10). Run this check again whenever a new idea is added.

| # | Conflict | Decision | Where |
|---|---|---|---|
| 1 | "No same subject back to back" vs today's planner grouping same-course sessions | same-course grouping removed; two sessions of the **same task** may still sit together | [[Scheduling algorithm]] R25–R26 |
| 2 | Automatic pull-forward vs today's replan preview | **every replan is automatic** and tells the user what moved; preview removed | R44, [[Removed features]] |
| 3 | Priority changes replan "from tomorrow" vs other automatic replans | **all** automatic replans start tomorrow; today changes only to save a deadline or to add work (finished early, empty day, "Study today") | R44, R56 |
| 4 | "Only chosen Books are scheduled" vs automatic missions (lectures, review missions, weak-topic reviews, cram drills) | automatic missions **only for chosen Books/assets** | R21d, [[Lecture]], [[Quiz game]] |
| 5 | Butler may never delete vs Undo of a butler creation | Undo **may remove what the butler created in that chat** | [[Chat module]], [[A20 Butler commands]] |
| 6 | Butler Undo vs live co-editing in shared Books | Undo reverts **only the butler's own changes**, keeping others' edits | [[Chat module]] |
| 7 | Lecture auto-rebuild vs constant live edits in shared Books | rebuild on **every change**, with the **changes highlighted** | [[Lecture]] |
| 8 | Exam target level 1–5 vs easy/medium/hard | the exam form **blocks contradicting choices** | [[Exam module]] |
| 9 | Deleting assets removes stars vs trash / version restore | **stars are effort and are never removed**; fake assets are caught **before** stars are given | [[Star]], [[A21 Effort and luck checks]] |
| 10 | Graded work allowed vs today's block on answer-key web searches | answer-key searches **allowed** | [[Chat module]] |
| 11 | Flash card "flip + self-mark" (Claude's earlier reading) vs what a flash card really is | flash card = **data asset** (term + answer) used to make questions; no self-marking | [[Asset]] |
| 12 | Rule-breaking "coefficient" read as "sessions kept" (Claude's earlier reading) vs the draft's meaning | coefficient = **deadline-risk measure**; rules break only to save a deadline | [[Scheduling algorithm]] R48–R55 |
| 13 | "Algorithm first" vs exam photo answers read by AI | approved **exception**: photo answers stay AI only | [[AI checking of algorithm results]] |
| 14 | "Every result goes through AI" vs Quiz game speed and exact counts | Quiz game checked **per 15-question session**; exact counts skip the AI check | [[AI checking of algorithm results]] |
| 15 | Butler answering everything + graded work vs "not an AI wrapper" | Books first with citations + learn nudge (offer lesson/quiz, log weak point) + **No-AI mode switch** | [[Chat module]], [[Global rules]] |
| 16 | Rest days vs streak | rest days **don't count** (streak neither grows nor breaks) | [[Star]] |
| 17 | Lecture across several Books vs per-Book schedule choice | scheduled **as a whole** if **any** of its Books is chosen | [[Lecture]] |

| 18 | "AI checks every result" ([[AI checking of algorithm results]]) vs "only low confidence" ([[A17 AI referee]] Runs when, [[System logic]] flow 6) | **only low confidence** | [[Decisions 2026-12-11]] D7 |
| 19 | Butler without AI: rule commands + passages vs "turn it off like Claude out of tokens" | **butler fully off**; offline classifier dropped | [[Decisions 2026-12-11]] D10 |
| 20 | Book sharing vs ADR 0015 (shared library dropped) | **sharing kept, both steps must**; a shared Book always has an owner | [[Decisions 2026-12-11]] D13 |
| 21 | Background work vs ADR 0005 (no workers) | **lazy jobs on the next request** | [[Decisions 2026-12-11]] D8 |
| 22 | "No fixed deadline" vs the course | **deadline 22:00 on 2026-12-12**, relay work with a beacon | [[Decisions 2026-12-11]] D1–D3 |

Still open (not conflicts, but undecided): see [[Open questions]].
