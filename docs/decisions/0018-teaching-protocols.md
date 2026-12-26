# 0018. Teaching protocols, learner level for every school level, urgency by code

Date: 2026-11-27 · Status: accepted (not built) · Decider: lead (Khôi)

## Context
StudyMate was written for university students: AGENTS.md §1, the README and every prompt in
`src/ai/prompts/` say so. The chat teaches with a few long prompts (`chat_protocol.md`,
`guided_tutor.md`, `support.md`, ...) and the guided tutor of [ADR 0009](0009-guided-tutor.md).
The lead wants the AI to follow short "scripts" per situation (learn a file, cram before an exam,
solve a problem with several references, a stressed student, exam grading, scheduling) and to
serve younger students too.

Agent 1 researched this on its branch `worktree-agent-ac3b6d21a1ccbbe1e`, in `docs/agents/agent1/`:
references, an inventory of today's prompts and checks, 35 situations
([situations.md](../agents/agent1/situations.md)), the shared framework
([protocols/00-framework.md](../agents/agent1/protocols/00-framework.md)), 14 draft cards, tool
contracts and the chat message parts for Agent 2
([message-parts.md](../agents/agent1/message-parts.md)).

## Decision
- **Audience: every student**, primary, middle and high school and university. It is a small
  class project, not public; no legal review is planned. Web search stays on for every level.
- **Learner level** (primary / middle / high / university) is **inferred by the AI** from what the
  student posts, **saved on the account**, and **correctable by a chip** (use case ACC-12). The
  field is proposed (`User.learner_level` in Agent 1's framework) and needs a `schema:` PR by the
  lead. This differs from Agent 1's draft, where code never guessed the level.
- **Teaching protocols ("cards").** Small Markdown cards in `src/ai/prompts/` (Agent 1 proposes the
  `protocols/` subfolder), about 400–600 tokens each with one level block kept. **Code picks the
  card** (a selection table after `route_request`; the model never chooses), **code checks the
  answer** (pure functions, like `check_answer` and `check_guided`), with **one rewrite** and then
  a **fixed fallback**. Structured output only through `generate_json` with a `schemas.py` model.
  Each step is labelled hard or cheap for the model tiers of [ADR 0016](0016-model-tiers.md).
- **Urgency is computed by code** from the planner (task deadline, hours left, free hours, risk)
  or a deadline the student states; never by the AI. The AI may help estimate a task's effort
  (hours), which code then uses.
- **Lesson plan visible.** The full lesson plan is shown as a navigable tree of units with time
  estimates in a **"lesson" tab of the existing Ask StudyMate side panel** (use case CHT-17). This
  replaces Agent 1's "hidden plan" (only the current and next unit shown). Check-question answers,
  quiz answers before submission and reference solutions still stay on the server.
- **Graded work.** When code cannot tell whether work is graded, the AI **asks the student whether
  they need the answer or want to learn** (use case CHT-18). Graded work is never solved in full,
  as in CHT-05 and ADR 0009.
- **Code files and diagrams.** Code-file uploads (use case LIB-14) and diagram reading (LIB-15) are
  added, so the "solve with several references" protocol can read `demo.py` and a workflow
  picture.
- **Crisis stays code-only**: fixed texts from `src/orchestrator/messages.py`, no card, no AI
  call. Level-aware texts and any helpline number need an official source before they go in.

## Options considered
- **One long script per request type**: free models follow short, concrete rules better, and a
  long prompt costs tokens against the free per-minute limits (ADR 0007).
- **Let the model pick its own script**: not traceable, and against the routing rule the course
  grades (explicit routing, deterministic logic).
- **Level asked only in onboarding** (Agent 1's draft): one more step, and wrong when the student
  skips it; the inferred level plus a chip fixes both.

## Consequences
- The guided tutor of ADR 0009 is extended by these cards (see its update of 2026-11-27).
- Build order follows Agent 1's README: one `schema:` PR first (learner level, urgency, lesson
  state, the cards' JSON outputs, message parts), then the framework with stub tests, then card by
  card, each prompt change with an eval before and after (docs/ai-integration.md).
- `support.md` and `grade_essay.md` are replaced by the `support_stressed` and
  `exam_grade_essay` cards (2026-11-28, evals in `eval/results/*-after-followups.json`);
  `explain_general.md` stays for the quiz-answer grading path of `compose_answer`.
- Every prompt and the README still say "university students"; they change in the card PRs and a
  small docs PR, not here.
- The proposed endpoint `GET /chat/conversations/{id}/lesson` and the message parts in
  message-parts.md are proposals until they are in docs/api.md and schemas.py.
- Open from Agent 1's questions: unit-quiz answers and mastery, flagged chunks in quizzes, the
  urgency constants, the hard-tier budget, the revisit card (option A or B).
