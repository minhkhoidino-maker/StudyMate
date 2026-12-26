# 0019. Schedule changes from chat: the AI reads the request, the schedule shows a draft, Save writes it

Date: 2026-11-29 · Status: accepted · Decider: lead (Khôi)

## Context
The lead asked the schedule chat to move one subject's date. The answer was a plan preview with
every task, rearranged. Cause, in `plan_by_chat` (`src/orchestrator/handlers.py`): rules read the
message first and only know a few words ("dời", "gia hạn", "deadline", "buổi"); the check that
would ask the AI uses the same narrow list, so "đổi ngày lab 3 sang thứ 6", "change the date" or
"reschedule" matched nothing, and the last branch ("the student has tasks, so preview a new plan")
answered instead. This is finding F3 of the teaching-workflow review: rules guess before the AI.

The lead wants a small change to happen directly, without a board, asking only when necessary,
and nothing written to the database until the student presses Save.

## Decision
- **The AI reads the request.** On the planner route, a message that is not plainly "make me a
  plan" goes to one cheap AI call (`src/ai/prompts/schedule_edit.md`) with the student's open
  tasks and upcoming sessions as a short numbered list (id, title, day, time, deadline). It
  answers with `ChatTaskIntent`: the operation, the task or session id, the new day, time,
  deadline or priority, or one `question` when the message is unclear. The rules stay as the
  offline fallback (stub provider, AI unavailable).
- **Code checks it.** The id must be one of the student's own items, a new deadline must be in
  the future, a moved session must fit the student's free time without a clash and end before its
  task's deadline (the same checks `PATCH /sessions/{id}` runs). A failed check turns into one
  short question, never a plan.
- **A draft, not a write.** A single small change (move or skip one session, a new deadline, mark
  done, priority) comes back as a `schedule_draft` card with a one-line reply. The schedule shows
  the change at once in a draft style with Undo; several drafts can pile up. **Save** sends each
  draft to the normal `PATCH /tasks/{id}`, `PATCH /sessions/{id}` or `DELETE /sessions/{id}`.
  Undo and closing the tab write nothing. Save is the confirm button of engineering rule 4.9, so that
  rule is unchanged.
- **Still asked first:** a delete, several matching items (picker card), an unclear day, a
  clash, or a change to several items at once.
- **A whole new plan only on request** ("lập kế hoạch", "xếp lại lịch", "plan my week"); the
  plan preview card is unchanged.

## Consequences
- One cheap AI call per schedule message that is not a plan request; counted in
  `RequestLog.llm_calls` as every call is.
- Drafts live in the browser (session storage) until Save; another device does not see them.
- Tests run with the stub provider; the lead's example message is a frozen test.
