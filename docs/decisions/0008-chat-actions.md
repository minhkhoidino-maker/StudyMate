# 0008. Chat actions on existing tasks and sessions, always through a confirm card

Date: 2026-11-20 · Status: proposed (Khoa, chat owner since 2026-11-20) · Decider: lead

## Context
Plan by chat (CHT-02) could add tasks and preview a plan, but "lab 3 is done", "move the lab 3
deadline to Saturday" or "I'm busy tonight, move my session to tomorrow" got a new-task card or a
clarify chip. Students had to leave the chat for Schedule to make small changes. A free
"AI calls tools" agent would fix that, but it breaks engineering rule 4.9 (no data change without a button)
and is hard to test and grade (the rubric rewards explicit routing and deterministic logic).

## Decision
- The chat proposes, the student confirms. New card types (schema v1.8): `task_update` (done, new
  deadline, new priority), `task_delete`, `session_change` (move or skip) and `task_pick` (several
  tasks or sessions match: one button each, the chosen card shows next). Every button calls the
  normal endpoint (`PATCH /tasks/{id}`, `DELETE /tasks/{id}`, `PATCH /sessions/{id}`,
  `DELETE /sessions/{id}`), so the planner's own checks still apply.
- **Rules first, AI second.** `src/planner/chat_actions.py` reads the action with keyword rules
  (vi + en) and the new values with the quick-add date parser. Only a message with action words but
  no sure rule ("bỏ luôn đồ án nhóm đi") goes to `generate_json(chat_intent.md, ChatTaskIntent)`.
- **Code finds the task**: word overlap between the message and task titles + course codes;
  ties become a picker. Moving a session: code proposes the same time on the new day if it fits,
  else the first free start of the same length (`scheduler.check_move`); the student can edit it.
- "How much did I study this week?" is answered by code from `progress.week_progress` and
  `course_progress`: no AI, no card.
- "Skip" deletes a future planned session (it is not "missed"); the card then offers "Update my
  plan" (`POST /plans/generate` → the usual preview).

## Consequences
- Small changes from chat in one tap, with the same validation as Schedule.
- Messages are routed to `planner` by a rule before the other route rules; delete needs a task word
  ("delete a node in a BST" stays `explain`). Routing eval 53/53 after the change.
- `eval/run_actions.py`: rules alone 19/22 (86.4 %), rules + AI 22/22 with 5 LLM calls; no message
  that is not an action became one.
- Not covered: marking a session done/partial from chat (Schedule does it), several changes in one
  message, undo after confirming.

## Update 2026-11-25 (Khoa, from Hà's manual tests TEST_AI / TEST_AI_3)
Study requests were read as planner actions, so the student got a canned planner line instead of
an answer:
- "Hãy dạy tôi pointer… Đợi tôi làm xong rồi mới chuyển phần" matched the task-done rule
  ("làm xong") and got "Bạn chưa có việc nào". Now a request to be taught (`TEACH_PATTERNS`:
  "dạy/giảng cho mình", "teach me", "hướng dẫn từng bước") never matches an action or planner
  rule. The LLM router still decides it, because it reads the chat and declines cheating that
  the rules miss.
- "Lập kế hoạch ôn thi… Chỉ đề xuất, không tự động thêm vào lịch" matched the planner rule and,
  with no course yet, answered "Add a course first". Now a plan in words only (`STUDY_PATTERNS`:
  "chỉ đề xuất", "không thêm/tạo/lưu", "just suggest", "don't add") goes to the teacher. And when
  the planner still gets a request before the student has a course (`NO_COURSE`), the teacher
  writes the plan in words, after the line "nothing was added to your schedule".
- "c" / "đáp án A" right after the assistant listed options A–D was routed as a new quiz request
  ("Câu hỏi nên lấy từ tài liệu nào?"). Now it is the answer to that question (route explain,
  `answers_last_question`), and the teacher grades it with the conversation.

Routing benchmark (rules only, `LLM_PROVIDER=stub`), 9 new cases R-063..R-071 (`history` is a new
optional field of a case): 0.789 before, 0.859 after on 71 cases. The 2 teaching cases are left to
the LLM router, so with the stub they count as misses, like the 8 older LLM-only cases.

Tried on the local app with the real providers the same day: the graded reply first re-explained
another topic, because the teacher's explanation table and its rewrite were applied to it. Now
`compose_answer(grading=True)` tells the model it is grading, skips the table check and the
"explain it another way" note. Still open: if the graded reply forgets the next question, the
next letter has no options to answer and is routed by the LLM again.

## Update 2026-11-26 (Khôi, review of PR #31)
The plan-in-words rule matched any "đừng tạo / không thêm / đừng lưu / don't add", before the
action, exam and LLM rules: "đừng tạo task mới, xoá task Lab 3 đi" lost its delete card, "tạo đề
thi 10 câu…, đừng lưu" was not an exam, and "just suggest the answers to my midterm exam" went
to the teacher without the LLM router, which declines cheating the rules miss. Now the rule also
needs a plan word ("kế hoạch", "lộ trình", "lịch học/ôn", "plan", "roadmap", "timetable"), no
task action (`detect_op`) and no answer-key words (`policy.asks_web_for_graded_work`). Routing
benchmark (rules only, 4 new cases R-072..R-075): 0.813 → 0.853 on 75 cases; R-075 is left to
the LLM router, so it misses with the stub, like the 10 older LLM-only cases.
