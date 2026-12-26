# Card: offer_revisit (dynamically ask whether to schedule a revisit of unfinished or weak knowledge)

After a lesson, a failed unit quiz, a weak exam topic or a lesson left half-way, StudyMate asks:
"Hẹn ôn lại con trỏ vào Thứ Năm 19:00–19:30 nhé?" with a confirm card. Code decides **whether**,
**what** and **when**; the AI only words a one-line offer (or code uses a template).

Status: proposal. Prompt file: `src/ai/prompts/protocols/offer_revisit.md`. Check:
`check_offer` **(new)**. Trigger and slot code: `src/orchestrator/revisit.py` **(new)**.

## 1. Purpose

Spaced review is one of the strongest study techniques (R1, R3), but students believe cramming
works better (R4, not opened) and rarely plan reviews themselves. A concrete time makes it more
likely to happen (R21). The offer must be rare, specific and easy to decline.

## 2. When code selects it (`revisit_trigger(ctx, result)`, after each answer)

| Trigger | Source of truth (exists unless marked) | Topic |
|---|---|---|
| unit quiz score < 2/3, or the unit was re-taught | `LessonState.unit_status` **(new)** | the unit title |
| lesson left with units not done (`status = "left"`), or idle ≥ 24 h with units left | `LessonState` | "the rest of <lesson topic>" |
| lesson finished (spaced review) | `LessonState.status = "done"` | the lesson topic |
| a topic became weak after an exam attempt | `planner.service.weak_topics` (service.py:957: accuracy < 0.6 with ≥ 3 answers, PRG-02) compared before/after `submit_attempt` | the topic |
| a planned session on the topic was marked missed | SCH-06 `SessionStatus.missed` | the task title |

**Never offer** (code): during urgency `near` with window `hours` (no time; the cram card handles
it); more than **one offer per conversation per day**; the same topic declined in the last 7 days
(`LessonState.revisit_declined_at` **(new)**); private chats (SET-05: nothing to remember the
decline with). No parent confirmation for any level (lead, Q4).

## 3. When (the slot), all code

Gap (R3: the best gap grows with the time until the test; aligned with EXM-14's 1/3/7 days):

| Time until the linked test or deadline | Gap |
|---|---|
| near (≤ 36 h) | tonight or tomorrow morning, before the deadline, if a free 30-minute slot exists |
| ≤ 7 days | 1 day |
| ≤ 30 days | 3 days |
| no deadline or > 30 days | 7 days for a finished lesson; 1 day for a weak or unfinished unit |

Slot: the first free window of `MIN_SESSION_MIN` (30 minutes, scheduler.py:26) on the target day
inside the student's study window and free time (`scheduler.day_free_timeline`, scheduler.py:726,
minus existing sessions); none that day → the next day; none in 3 days → offer without a time
("Tuần này bạn kín lịch; thêm vào kế hoạch để planner xếp nhé?").

Length: 30 minutes (one unit or 2–3 weak topics), the planner's minimum, for every level (lead, Q4).

## 4. What gets written (on confirm only)

**Lead's decision (Q5): option A** (two presses, existing cards). Option B is kept below only as
the record of what was considered:

- **A. Existing card `task_confirm`:** a `self_study` task "Ôn lại: <topic>" (est 0.5 h, deadline
  = end of the target day, course of the lesson's file, priority normal). "Save" → `POST /tasks`,
  then `POST /plans/generate` → the usual `plan_preview` (api.md "Action cards"). The planner
  places it (probably in the computed slot); the student accepts the preview. Two presses, all
  existing endpoints, the planner's checks apply.
- **B. New card `revisit` / `session_create`:** shows the exact slot (editable); "Hẹn" → `POST
  /tasks` (when no task exists) and `POST /sessions` with `locked: true`. One press, but it chains
  two writes behind one confirmation, which is IDEA-001's open question ("Can one confirmation
  cover several chained write tools?"). Not chosen.

## 5. Inputs to the AI

```
Reply in Vietnamese.
Level: middle
Trigger (from code): quiz_low
Topic: con trỏ và địa chỉ
Slot (from code): Thứ Năm 28/11, 19:00–19:30          (or: none)
Linked deadline (from code): Kiểm tra giữa kỳ, Thứ Hai 02/12   (or: none)
```

No history, no sources: the offer is one sentence.

## 6. Flow

```
answer done → revisit_trigger → none → nothing
                              → trigger → slot (code) → OFFER text (cheap, or template)
                              → part: revisit offer + card (option A or B)
student: [Hẹn] → card's endpoint(s)      [Không, cảm ơn] → revisit_declined_at = now
```

The offer is a **part appended to the answer** (see [../message-parts.md](../message-parts.md)),
not a separate assistant message, so it never interrupts a lesson turn's question.

## 7. Level blocks

| Level | Wording | Extra |
|---|---|---|
| primary | "Mình hẹn em ôn lại phân số vào Thứ Năm lúc 7 giờ tối nhé?" | short |
| middle | short, friendly | |
| high | may name the linked test | |
| university | may name the linked test and why the gap ("ôn cách 1 ngày giúp nhớ lâu hơn") | the "why" clause only for university and high |

## 8. Tools

| Tool | Kind | When |
|---|---|---|
| `get_lesson_state` | read | trigger |
| `get_topic_mastery` / `get_weak_topics` | read | trigger |
| `get_exam_results` | read | trigger after an attempt |
| `get_free_time` | read | slot |
| `get_deadlines` | read | gap |
| `propose_revisit` | write → `task_confirm` (A) or `revisit` (B) card, **confirm** | offer |

## 9. Hard vs cheap

| Step | Tier |
|---|---|
| trigger, never-offer rules, gap, slot, card | code |
| offer sentence | cheap, or the code template |
| rewrite | none: template |

## 10. Code checks and fallback

`check_offer(text, topic, slot, lang, level)` **(new)**: one sentence, ends with "?", ≤ 30 words
(primary ≤ 20); names the topic (accent-folded); names the slot's day and hour when a slot exists
(and no other day or hour, so the text never disagrees with the card); no claim of having
scheduled it ("đã hẹn", "đã thêm", "scheduled", "added"); language. Fail or AI down → template
`revisit_offer` **(new)** in `messages.py`: vi "Hẹn ôn lại {topic} vào {day} {start}–{end} nhé?",
en "Shall we review {topic} on {day}, {start}–{end}?".

## 11. Token budget

Card ≈ 250 + data ≈ 60 → output ≤ 50.

## 12. References

R1, R3 (spacing and the gap), R4 (students prefer cramming; not opened), R21 (concrete when/where),
R7 (weekly and monthly review), R14 (self-assessment: the "Còn mơ hồ" chip in a lesson is a trigger
too, via unit status).

## 13. Draft prompt: `src/ai/prompts/protocols/offer_revisit.md` (cheap)

```markdown
<!-- card: offer_revisit · version 1 · tier cheap · output RevisitOffer · check check_offer -->
You write ONE short, friendly sentence that offers the student a review session. Code has already
chosen the topic and the time, and will show a card with a button. Nothing is scheduled unless
the student presses it, so never say it is already scheduled.

Data lines give: reply language, Level, Trigger, Topic, Slot (or none) and Linked deadline (or
none).
- Name the Topic. If there is a Slot, name its day and time exactly as given, and no other time.
- Trigger quiz_low or unit_retaught: the topic needs one more go. lesson_left: finish the rest.
  lesson_done: a short review so it sticks. weak_topic: practise the weak topic. session_missed:
  catch up the missed session.
- Slot none: offer to add it to the plan so the planner finds a time.
- No pressure, no guilt, no exclamation marks.
Return `text`: one sentence ending with "?".

<!-- level: primary -->
Level: primary school pupil. At most 20 words, very simple. Call the student "em".
<!-- /level -->
<!-- level: middle -->
Level: middle school. At most 25 words. Call the student "bạn".
<!-- /level -->
<!-- level: high -->
Level: high school. At most 30 words. You may name the Linked deadline.
<!-- /level -->
<!-- level: university -->
Level: university. At most 30 words. You may name the Linked deadline and add a short reason
("ôn cách một ngày giúp nhớ lâu hơn" / "spacing it out helps it stick").
<!-- /level -->
```
