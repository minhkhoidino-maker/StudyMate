# 0009. Guided tutor mode: a toggle, the last 6 messages, and the solution only after a try

Date: 2026-11-21 · Status: proposed (Khoa, chat owner) · Decider: lead

## Context
The chat answers each message on its own: it does not read earlier messages. That is fine for
"what is a stack?", but a tutor that teaches step by step (CHT-14: ask first, one step, a
question, hints before the solution) must know what was said a moment ago. Khoa also asked for
the teaching rules of a common "AI teacher + supporter" prompt: diagnose first, scaffold, check
understanding, active recall, choices of what to do next.

## Decision
- **Toggle, not default.** A "Học từng bước / Step by step" button in the composer sends
  `ChatSend.guided` (schema v1.9). Off: the chat answers directly, as before. Asking a diagnostic
  question before every quick question would slow everyone down and double the AI calls.
- **Memory only in guided mode**: the server reads the last 6 messages of the conversation
  (`handlers._lesson_history`) and sends them as data in `<history>` tags. Private chats
  (SET-05) store no texts, so they have no memory; the page says so under the toggle.
- **Routing**: the LLM router still runs (Vietnamese cheating requests are caught only there).
  Then clarify, fallback and general (not dates or crisis) become `explain`, because in a
  lesson "cho mình gợi ý" or "chắc là n = 0" is the next step, not a vague message.
- **Prompt `guided_tutor.md`**: a new topic starts with one question about what the student knows;
  then one step and one question per turn; after a wrong attempt, praise what is right and point
  to the gap without writing the fix; the full solution only when the student asks ("cho mình
  xem lời giải", detected by code) or after two attempts; graded work is never solved in full.
- **Checked by code** (`check_guided`): ≤ 150 words, ends with a question, language, no HTML,
  citation when files were used; one rewrite when it fails.
- **Next-step buttons everywhere** (CHT-10): normal answers get three buttons built by code
  (`next_steps.teacher_replies`) that carry the topic, because the chat has no memory outside
  guided mode: "Ví dụ thực tế về đệ quy", "Giải thích đệ quy dễ hơn", "Học đệ quy từng bước"
  (this one turns guided mode on). Normal-level answers now also end with a check question.

## Consequences
- A guided turn costs the router call plus one or two answer calls, and more tokens (history).
- `eval/run_guided.py`: 8 lesson cases, first run 7/8 (the tutor wrote the corrected code after
  a wrong attempt), 8/8 after the prompt fix.
- Not done: a lesson summary at the end, saving the toggle on the server, memory in normal chat.

## Update 2026-11-24 (Khôi, review of PRs #16–#25)
Memory is no longer 6 messages and no longer only in guided mode: since 2026-11-23 (CHT-01,
`orchestrator/memory.py`) normal chat reads up to 12 messages (4000 characters) and guided mode up
to 16 (9000 characters); the router still sees only the last 4. The title is kept as decided.

## Update 2026-11-25 (Khoa, Hà's TEST_AI_2 case 2.4)
Five facts the student gave in message 1 ("Hà, C++, giữa kỳ 7.5, mục tiêu 9, yếu Pointer") were
gone by message 15, because only the last 12 messages are read. Now when a chat is longer than
that, the student's first message is kept too, marked `PINNED_PREFIX`, and `fit_budget` never
drops it (it still counts toward the character budget). On the local app with the real
providers, after 8 turns the recall question got all 5 facts back.

## Update 2026-11-25: asking to be taught starts guided mode (CHT-14)

Khoa's test on the local app: "dạy mình phần 1" got a normal one-shot answer, because guided
mode only started from the "Học … từng bước" button. Now a message that asks to be taught
(`TEACH_PATTERNS`: "dạy / giảng (cho) mình…", "teach me…", "hướng dẫn … từng bước") is run in
guided mode by `pipeline.run`, and the chat page turns the mode on before sending such a
message (`ASKS_TO_BE_TAUGHT`, the same words), so the next messages stay in the lesson. The student can still switch it off. Other messages are not changed.

## Update 2026-11-26 (Khôi, review of PR #31)
`recent_messages` decided that older messages were left out with `len(rows) > limit`, but it
first drops the message being answered when that one is already stored, and then `rows` never
holds more than `limit`, so the first message was lost. The chat service's session does not
autoflush, so the real chat was not hit; the check now reads the kept window (`len(kept) ==
limit`), which works both ways. New tests: the stored-message case, a full window that already
holds the first message (no copy), and the whole path through `POST /chat`.

## Update 2026-11-27 (Khôi, lead decisions for the three-agent project)
The guided tutor is extended by the new teaching-protocol cards of
[ADR 0018](0018-teaching-protocols.md): learning a file unit by unit, cram review before a near
deadline, and guided solving with several references, each picked and checked by code. The rules
above stay: one step and one question per turn, hints before the solution, graded work never
solved in full. When code cannot tell whether work is graded, the AI now asks the student whether
they need the answer or want to learn (CHT-18).
