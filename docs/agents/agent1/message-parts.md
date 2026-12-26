# Message parts: what the chat UI must show and animate

For Agent 2 (UI design). Updated 2026-11-27 with the lead's answers. The shapes below are the ones
in **schema v1.17** (branch `lead/schema-teaching-protocols`, `src/models/schemas.py`, section
"v1.17 teaching protocols"); the frontend gets them with `npm run gen:types` (AGENTS.md section 4).
If this file and `schemas.py` ever differ, `schemas.py` wins.

## 1. Why parts

Today a chat answer is `Response{text, sources, action, quick_replies, checks_passed, web_sources}`
and the stream sends `status` steps, text `delta`s, a `replace` after a rewrite, and `done`
(`ChatStreamEvent`, ADR 0014). Lessons, cram drills and guided solving need more than one Markdown
block: a term list before the explanation, a progress line, a quiz with buttons, an offer card
after the answer, choice chips with values, and a side tab with the lesson's tree.

v1.17: `Response.parts: list[MessagePart] = []`, typed blocks in display order. When `parts` is
empty the UI renders exactly as today. When present, the part of kind `text` stands for
`Response.text` (so streaming the text stays as it is); the other parts are placed around it.
`Message.parts` is stored like `Message.action`, so a reopened chat re-renders them (old messages
have `NULL` there, read as `[]`).

`MessagePart` is a discriminated union on `kind`. Every part has an `id` (unique in the message).

## 2. The parts

### 2.1 `text` → `TextPart {kind: "text", id: "text"}`

Placeholder for `Response.text` (Markdown, streamed, math as `$$ … $$` rendered by KaTeX, ADR
0013). Bold and italic spans are linked to terms by the `term_block` part (2.2), not by character
offsets (offsets break when the text is rewritten or streamed).

### 2.2 `term_block` → `TermBlockPart` (definitions list per step, R9)

```json
{"kind": "term_block", "id": "tb-2-1", "unit_index": 2, "sub_unit_index": 1,
 "terms": [
   {"term_id": "t5", "term": "con trỏ", "definition": "biến lưu địa chỉ của một biến khác",
    "example": "int* p = &x;", "page": 7, "file_name": "OOP_week4.pdf", "chunk_id": 812,
    "status": "new", "unit_index": 2, "sub_unit_index": 1},
   {"term_id": "t2", "term": "biến", "definition": "...", "status": "recall"}
 ]}
```

- Shown **before** the `text` part of a teaching turn. Built by code from the plan, never by the
  model on the fly, so the definitions match the source. Flagged passages never give terms (Q7).
- In the text, `**con trỏ**` (accent-insensitive match on `term`) gets the **new term** style and
  opens a small popover with the definition and example; `*biến*` (status `recall`) gets the
  **recall** style, and its popover says where it was learned ("Phần 1").
- The page chip opens the file viewer at that page (CHT-03 behaviour).
- Animation: terms enter one after another (short stagger); when the streaming text reaches a bold
  term of the block, the matching row gets a brief highlight. Respect reduced motion. Durations
  from `docs/frontend-design.md`.

### 2.3 `unit_progress` → `UnitProgressPart`

```json
{"kind": "unit_progress", "id": "up", "lesson_id": 41, "mode": "lesson",
 "unit_index": 2, "unit_count": 3, "sub_unit_index": 1, "sub_unit_count": 4,
 "title": "Con trỏ và địa chỉ", "status": "teaching", "minutes_left": 45}
```

- `mode`: `lesson` | `cram` | `solve`. `status`: `pending` | `teaching` | `done` | `weak` |
  `retaught`. Cram uses `unit_index/unit_count` for points; solve for sub-goals (sub-unit fields
  0).
- Shows "Phần 2/3 · Bước 1/4 · Con trỏ và địa chỉ · còn ~45 phút" and links to the tree (2.10).
- Animation: the line fills when a step becomes `done`; `retaught` and `weak` use a neutral style
  (not red, no shaming).

### 2.4 `unit_quiz` → `UnitQuizPart`

```json
{"kind": "unit_quiz", "id": "q-2", "quiz_id": "L41-U2-1", "lesson_id": 41, "unit_index": 2,
 "items": [
   {"item_id": "i1", "type": "multiple_choice", "text": "...", "options": ["...", "...", "...", "..."], "term_id": "t5"},
   {"item_id": "i2", "type": "true_false", "text": "...", "term_id": "t6"},
   {"item_id": "i3", "type": "fill_blank", "text": "... ___ ...", "term_id": "t2", "from_earlier_unit": true}
 ]}
```

- No answers in the part. The student answers with buttons / a short input; the UI sends
  `QuizSubmit {quiz_id, answers: [{item_id, answer}]}` to `POST /chat/lessons/{lesson_id}/quiz`
  **(new endpoint, built with the orchestrator code)** → `QuizResult {quiz_id, results: [{item_id,
  correct, credit, answer, explanation, source}], score, passed}`. Graded by code. Each graded item
  is stored as a `LessonAnswer` and counts toward topic mastery and readiness (lead, Q6).
- After the results the UI asks for the next turn with a normal chat send carrying `choice`
  (2.7), so the conversation continues in one place.
- Animation: each item reveals right/wrong with the correct answer and the source sentence; the
  score shows at the end; a passed quiz moves `unit_progress` forward.

### 2.5 `action` → `ActionPart {kind: "action", id, card: ActionCard}`

The existing `ActionCard` as a part, so a card can sit after the text and after a quiz.
`Response.action` stays for old clients. New card type in v1.17: `session_create` (one study
session, editable day/time; button → `POST /sessions`, which exists). Revisits use the existing
`task_confirm` card (lead, Q5: option A). Rule unchanged: nothing is saved until the button is
pressed.

### 2.6 `revisit_offer` → `RevisitOfferPart`

```json
{"kind": "revisit_offer", "id": "rv", "text": "Hẹn ôn lại con trỏ vào Thứ Năm 19:00–19:30 nhé?",
 "topic": "con trỏ", "slot": {"on_date": "2026-11-28", "start": "19:00:00", "end": "19:30:00"},
 "card": {"type": "task_confirm", "payload": {"...": "..."}}}
```

- Appended after the answer, never instead of the lesson's question. Two buttons: accept (the
  card's own "Save", then the plan preview) and "Không, cảm ơn" (UI sends `choice: {part_id: "rv",
  value: "decline"}` so code stores `revisit_declined_at`).
- Animation: gentle entrance after the text finishes streaming; dismiss collapses it.

### 2.7 `choices` → `ChoicesPart` (chips that carry a value)

```json
{"kind": "choices", "id": "diag", "purpose": "diagnostic",
 "options": [{"label": "Chưa học gì", "value": "novice"},
             {"label": "Học rồi, cần ôn", "value": "review"},
             {"label": "Chỉ cần ý chính", "value": "overview"}]}
```

`purpose` (`ChoicePurpose`):

| purpose | Where | Example options |
|---|---|---|
| `diagnostic` | file_lesson start | Chưa học gì / Học rồi, cần ôn / Chỉ cần ý chính |
| `self_rating` | after a unit | Hiểu rồi / Còn mơ hồ |
| `pick_part`, `pick_file` | long file, no file found | headings / the student's files |
| `level` | after the AI saved a learner level (lead, Q1) | Đúng rồi / Tiểu học / Cấp 2 / Cấp 3 / Đại học |
| `learn_intent` | guided_solve when integrity is unclear (lead, Q8) | Cần đáp án ngay / Hướng dẫn mình tự làm |
| `tree` | not a chip: the side tab's tree uses the same `choice` to jump to a sub-unit (value "u2.s1") | – |
| `decline` | revisit offer "Không, cảm ơn" | – |

A press sends a normal chat message whose text is the label **and** `ChatSend.choice =
ChoiceAnswer {part_id, value}` (v1.17), so code reads the value, not the wording. `quick_replies`
stay plain text.

### 2.8 Thinking and tool states (streamed, not parts)

`ChatStreamStep` (v1.17 additions in bold): understanding, searching_files, searching_web,
writing, **planning_lesson**, **running_tool**, **checking_answer**, **rewriting**.
`ChatStreamEvent.tool: str | None` (v1.17) names the tool for `running_tool`.

| Step | Label (i18n key, example) | When |
|---|---|---|
| `planning_lesson` | "Đang chia bài thành từng phần…" | hard plan call (lesson, cram, solve) |
| `running_tool` + `tool` | "Đang xem lịch của bạn…", "Đang xem kết quả bài kiểm tra…" (one key per tool name, tools.md) | any read tool |
| `checking_answer` | "Đang xem bài làm của bạn…" | solve_check, quiz grading |
| `rewriting` | "Đang viết lại cho rõ hơn…" | a failed check triggered the rewrite (then `replace` arrives, exists) |

The UI shows a "thinking" state for `understanding` / `planning_lesson`, a "tool running" chip
for `running_tool`, and must handle several steps in one turn.

### 2.9 `safety_banner` → `SafetyBannerPart` (crisis, fixed by code)

```json
{"kind": "safety_banner", "id": "sb", "level": "crisis",
 "contacts": [{"label": "Cấp cứu", "number": "115"},
              {"label": "Tổng đài quốc gia bảo vệ trẻ em", "number": "111"}]}
```

- Only with the fixed `support_crisis` text from code (no model). 111 is added for primary,
  middle and high levels; the number is confirmed on a .gov.vn page (references R27), and the label
  does not claim "free" or "24/7" because no official page says so.
- Prominent, calm, **no playful animation**, no mascot reaction; numbers are `tel:` links on
  phones.

### 2.10 The side chat "lesson" tab → `LessonView` (the plan as a tree)

**Lead's decision (Q9):** the student sees the **whole plan as a navigable tree** (units →
sub-units with time estimates), to know where they are and budget time. Not a message part: a read
model from `GET /chat/conversations/{id}/lesson` **(new endpoint, built with the orchestrator
code)**, refreshed after each turn.

```json
{"lesson_id": 41, "mode": "lesson", "status": "active", "title": "OOP tuần 4: con trỏ",
 "files": [{"id": 7, "name": "OOP_week4.pdf"}], "level": "university",
 "units": [
   {"index": 1, "title": "Biến và bộ nhớ", "goal": "...", "minutes": 20, "status": "done",
    "sub_units": [{"index": 1, "title": "Biến là gì", "goal": "...", "minutes": 10, "status": "done"},
                  {"index": 2, "title": "Địa chỉ ô nhớ", "goal": "...", "minutes": 10, "status": "done"}]},
   {"index": 2, "title": "Con trỏ", "goal": "...", "minutes": 35, "status": "teaching",
    "sub_units": [{"index": 1, "title": "Con trỏ và địa chỉ", "minutes": 10, "status": "teaching"},
                  {"index": 2, "title": "Toán tử *", "minutes": 10, "status": "pending"},
                  {"index": 3, "title": "Con trỏ null", "minutes": 15, "status": "pending"}]},
   {"index": 3, "title": "Con trỏ và mảng", "goal": "...", "minutes": 25, "status": "pending", "sub_units": ["..."]}
 ],
 "current_unit": 2, "current_sub_unit": 1,
 "minutes_total": 80, "minutes_left": 60,
 "terms": [{"term_id": "t1", "term": "biến", "definition": "...", "page": 3, "status": "recall", "unit_index": 1, "sub_unit_index": 1}],
 "weak": [],
 "subgoals": []}
```

- **Shown:** every unit and sub-unit title, goal, minutes and status; the current position;
  total and remaining minutes; terms learned so far (with pages); weak steps (neutral wording);
  for `solve`, the sub-goals with minutes; for `cram`, the points with the time left.
- **Navigation:** pressing a sub-unit sends `choice {part_id: "tree", value: "u2.s3"}`; code moves
  the lesson there; skipped steps stay `pending`, so the tree shows gaps.
- **Stays on the server:** check questions and expected answers, misconceptions, example seeds,
  quiz answers before submission, the solve plan's hints and reference solution.
- States: loading, empty ("Chưa có bài học nào trong cuộc trò chuyện này"), error (AGENTS.md 7.5);
  360 px: a bottom sheet with the tree collapsed to the current unit; 1280 px: side panel with the
  full tree. Keyboard: arrow keys move through the tree, Enter jumps (AGENTS.md 7.7).

## 3. Rules for all parts

- All UI labels through `t("chat.…")` in `en.json` and `vi.json` (AGENTS.md 7.3); model text and
  term definitions are content, not labels.
- Tokens only for colours (new term, recall term, progress, safety) in `tokens.css`; both themes
  (AGENTS.md 7.4).
- Every interactive part is keyboard reachable with a visible focus ring and a label (AGENTS.md 7.7).
- Old messages without parts render as today; unknown part kinds are skipped, not errors.
- No part or `LessonView` may carry server-only content (2.10 list); a test should assert that the
  serialized parts and view never contain `expected_answer`, `misconceptions`, `example_seed`,
  `reference_solution` or quiz answers before submit.

## 4. Schema list (v1.17)

`TextPart`, `TermView`, `TermBlockPart`, `UnitProgressPart`, `QuizItemPublic`, `UnitQuizPart`,
`ActionPart`, `SlotView`, `RevisitOfferPart`, `ChoiceOption`, `ChoicePurpose`, `ChoicesPart`,
`HelpContact`, `SafetyBannerPart`, the `MessagePart` union, `Response.parts`, `Message.parts`,
`ChoiceAnswer` + `ChatSend.choice` / `Request.choice`, `ChatStreamStep` additions +
`ChatStreamEvent.tool`, `LessonView` / `UnitView` / `SubUnitView` / `SubGoalView` /
`LessonFileRef`, `QuizSubmit` / `QuizAnswerIn` / `QuizItemResult` / `QuizResult`,
`ActionType.session_create`. The two endpoints come with the orchestrator PR.
