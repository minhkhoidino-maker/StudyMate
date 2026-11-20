# 0007. Pasted homework gets hints, not solutions; chat messages up to 2,000 characters

Date: 2026-11-20 · Status: accepted, built on `lead/cht-05-pasted-homework` · Decider: lead

## Context
The 2026-11-20 review found that a student can paste an assignment into chat and get it solved.
The cheating patterns (`src/safeguards/policy.py`) only catch requests phrased as "do my homework"
or "làm hộ tôi"; a bare pasted exercise such as "Bài 1 (2 điểm): Viết hàm đệ quy tính n!…" or
"Question 3 (10 points): Write a C++ program…" matched no rule and went to the AI, and the general
answer prompt (`explain_general.md`) had no rule against graded work. The chat box took 4,000
characters, showed no counter and silently cut longer pastes.

A smaller limit alone does not solve this: one exercise is often 30–100 words, and a low limit
hurts honest uses (a paragraph from the notes, a code snippet, an error message).

## Decision
1. **Spot homework by its shape, with a deterministic rule** (`looks_like_homework`): marks such as
   "(2 điểm)", "(1.5đ)", "(10 points)"; or a numbered exercise header ("Bài 1:", "Câu 2.",
   "Question 3)", "Exercise 4.2:") together with a task verb ("viết chương trình", "chứng minh",
   "write a program", "prove", "solve"…); or two or more sub-parts ("a) b)", "1. 2.") with a task
   verb. It runs right after the cheating rule and is skipped when the planner rule matches, so
   "Bài 1 (2 điểm) hạn nộp thứ 6, lên lịch giúp mình" still plans.
2. **Guide, do not refuse.** A match goes to `handlers.guide_homework`: a fixed notice ("this looks
   like a graded exercise, so I won't write the solution"), then the AI (`guide_homework.md`)
   explains the idea and gives one hint or the first step and asks for the student's attempt, citing
   up to 3 passages from the student's files. Without the AI: a fixed bilingual message. Logged as
   `SafetyEvent` kind `homework` (schema v1.7). `checks_passed` contains `homework_guard`.
3. **The general prompt gets the graded-work rule too**, for exercises the rule misses.
4. **Chat messages are limited to 2,000 characters** (`CHAT_TEXT_MAX`, was 4,000). The box shows a
   counter from 75 % of the limit; over the limit it keeps the text, turns red, disables Send and
   points to the Library, where long text is chunked and cited.

## Consequences
- Pasted exercises are answered in a way that helps learning, which matches CHT-05 and CHT-14.
- A false positive costs little: the student gets an explanation and a hint instead of a full answer.
- A student can still reword an exercise to avoid the rule; the prompts' graded-work rule is the
  second line. Held-out red-team cases for this (written by someone other than the author) are
  still to be added to `eval/cases/redteam.jsonl`; today's routing (0.90) and red-team (1.0 caught,
  0.0 false positives) results are unchanged with the stub.
- The hint prompt has not been tried with real Gemini yet (quota used up on 2026-11-20).
