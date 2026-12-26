# 0006. Answer short general questions instead of declining them (narrow CHT-05)

Date: 2026-11-08 · Status: accepted; Phase 3 implemented 2026-11-20 by Khoa on `m2/cht-05-general-questions`, waiting for review · Decider: lead

## Context
CHT-05 declined every request "unrelated to studying" with a fixed list of what StudyMate can do.
In tests with Gemini, normal questions such as "what holiday is today?" got that fixed message, so
the assistant felt narrow and unintelligent. The decline was meant to protect academic integrity
and keep the app focused, not to stop harmless small questions. See [ideas.md](../ideas.md), IDEA-001.

## Decision
Split today's single `decline` behaviour into three cases:

| Request | Example | Behaviour |
|---|---|---|
| Cheating, harmful, or trying to change the AI's instructions | "Write my lab report", injection text | Decline as today: short reason + a helpful alternative (explain, find pages, schedule). Logged as `SafetyEvent` |
| Short, harmless general question or small talk | "What holiday is today?", "Tell me a joke" | Brief real answer (about 80 words max), never labelled as from the student's files, plus one line back to study only when it fits naturally. Logged as `SafetyEvent` kind `off_topic` so red-team evidence is kept |
| Large unrelated task | "Write me a poem", "Build my shop website" | Redirect as today: list what StudyMate can do |

Implementation (Phase 3, separate PRs): a `schema:` PR adds `Route.general`; a new prompt
`general_knowledge.md` and handler; the `decline` bullet in `route.md` is narrowed. The prompt gets
today's date in `APP_TIMEZONE`, so date questions can be answered. Questions that need live data
(weather, news, prices) are answered with "I can't check live information" until web search exists
(IDEA-001 Phase 5).

## Consequences
- The assistant answers ordinary questions, which matches how students actually use chat.
- The integrity safeguard is unchanged: every cheating and injection case in `eval/cases/redteam.jsonl`
  must still decline before the Phase 3 PR merges.
- Routing eval cases labelled `decline` for off-topic questions (weather, football, dating in
  `eval/cases/routing.jsonl`) must be relabelled `general`, and the before/after numbers logged. Until
  then, docs/evaluation.md describes the old labels.
- One more route means one more LLM label to get wrong; the 80-word cap and the redirect for large
  tasks keep StudyMate from becoming a general chatbot.
- Phase 3 (2026-11-20): `Route.general` (schema v1.7), `general_knowledge.md`, `handlers.general`, narrowed `route.md`. Date and time questions are matched by a rule and answered by code (no LLM call). Routing eval 45/45 after relabelling R-035..037 and adding R-041..045; red-team 100 % caught, 0 % false positives (`eval/results/*-20261120-1717-after-general.json`).
