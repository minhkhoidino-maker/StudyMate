# Card: general_question (request type 1)

A random study question or a definition that is **not** answered from the student's files.
"Con trỏ là gì?", "Why is the sky blue?", "Phân số là gì ạ?", "explain big-O".

Status: proposal. Prompt file: `src/ai/prompts/protocols/general_question.md`. Check:
`check_general` **(new)**. Extends (does not duplicate) `explain_general.md` + `chat_protocol.md`;
small talk stays in `general_knowledge.md` (ADR 0006).

## 1. Purpose

Give a short, correct explanation shaped by the student's level, with one example and one check
question, so that even a one-off question teaches something (R1, R6). Today the same job is done
by `explain_general.md` (8 lines) with the whole `chat_protocol.md` appended (82 lines, ≈ 1,400
tokens). That is too long for free models and has no age levels. This card keeps the CHT-10 pass
table (so `answer_quality.check_answer` still applies) and adds learner levels in fewer tokens.

## 2. When code selects it

Selection row 9 in [00-framework.md](00-framework.md) section 5:

- route is `explain` or `fallback` (rules.py:81, pipeline.py:141), **and**
- no file is in scope: `request.attached_file_ids` empty and `asks_for_files(text)` false
  (rules.py:91), or files were searched and nothing passed `RETRIEVAL_MIN_SCORE` (then the answer
  starts with the existing "not from your files" label, CHT-01), **and**
- not a problem request (`is_problem_request`, see `guided_solve.md`), not a lesson request, not
  guided mode (guided mode keeps `guided_tutor.md`), **and**
- not (urgency `near` and review words): that goes to `cram_review`.

Mode line from code: `Mode: definition` when `DEFINE_WORDS` **(new)** match ("là gì", "nghĩa là
gì", "định nghĩa", "what is", "what are", "define", "meaning of"), else `Mode: question`.

## 3. Inputs

```
Reply in Vietnamese.
Level: middle
Explanation level: beginner            (CHT-10 toggle)
Mode: definition
Urgency (from code): far, task "Kiểm tra 15 phút Toán" on Fri 29/11   (or: none)
Student mood: stressed                 (only when wellbeing says so)
<recent_conversation> ... </recent_conversation>   (memory.history_block, data)
<message>Phân số là gì ạ?</message>
```

No `<source>` tags: this card never cites files. If the student then asks "tìm trong tài liệu",
the existing "Find … in my files" button (handlers.py:208) re-asks with files.

## 4. Teaching flow (one turn)

1. **Direct answer first**, one or two sentences. In definition mode the term is in **bold** once.
2. **One concrete example** from the level's world (R6: abstract ↔ concrete), starting
   "Ví dụ:" / "For example:".
3. **One contrast or variation** only if it prevents a common confusion ("Khác với …" / "Not to be
   confused with …"). Optional.
4. **One reminder** of earlier knowledge when it truly connects ("Nhớ lại: phép chia …"),
   preferably inside the example. Optional.
5. **Close by level:** beginner/normal → one "why/how" check question (R2, R6); exam_ready → key
   points list + "Mẹo thi:" / "Exam tip:" line (today's CHT-10 table, kept).
6. Urgency `far`: add nothing in the text; code adds a quick reply "Ôn chủ đề này trước <task>"
   that opens `offer_revisit`. Urgency `near`: one last line "Mai thi rồi: muốn ôn nhanh 3 câu
   không?" is added **by code** as a quick reply, not by the model.

## 5. Level blocks

| Level | Length (words) | Example world | Extra rule |
|---|---|---|---|
| primary | 40–110 | food, toys, animals, family | sentences ≤ 12 words; no jargon beyond the asked term; check question is a choice ("A hay B?") |
| middle | 50–160 | sport, phone, games, school | sentences ≤ 16 words; define any second term in brackets |
| high | 60–220 | daily life, THPT exam style | one formula or rule when the subject has one |
| university | CHT-10 ranges (40–260 / 60–380 / 30–260) | the course domain, code, real systems | correct terminology; a code block only for program code |

The effective length is the **stricter** of the learner-level range and the CHT-10 range.

## 6. Output format

Markdown text (generate_text, streamed). Bold only the asked term (definition mode) or at most
two key terms (question mode). No headings, no HTML, math as `$$ … $$` (ADR 0013).

## 7. Tools

None are called by this card. Code may attach quick replies: `teacher_replies` (next_steps.py:63),
"Find … in my files" when the student has files (handlers.py:147), the urgency chip (step 6).
No write tool, no confirm card.

## 8. Hard vs cheap

| Step | Tier |
|---|---|
| answer | cheap |
| rewrite after a failed check | hard |

## 9. Code checks, rewrite, fallback

`check_general(text, learner_level, explain_level, lang, mode, term)` **(new)** =
`answer_quality.check_answer(text, explain_level, lang, has_sources=False)` (answer_quality.py:71)
**plus**:

| Rule | Check |
|---|---|
| level_length | words within the stricter range of section 5 |
| sentence_length | primary/middle: mean words per sentence ≤ 12 / 16 |
| term_bold | definition mode: `**<term>**` present (term = `next_steps.topic_of(question)`, accents folded) |
| bold_cap | bold spans ≤ 2 (R10) |
| no_ability_praise | none of "thông minh", "giỏi quá", "so smart", "genius", "thiên tài" |
| no_repeat | existing word-overlap rule with the last answer (handlers.py:383) |
| math_not_code | math question: no formula in a code block or backticks, formulas in `$$ … $$` ([../math-and-markdown.md](../math-and-markdown.md)) |

Fail → one rewrite on the hard tier with the failed rules named (same text as
`compose_answer`'s retry, handlers.py:356). Still failing → keep the better of the two, without
`protocol` in `checks_passed` (today's behaviour). AI down → `msg("ai_unavailable_no_hits")`
(handlers.py:188).

## 10. Token budget

Card ≈ 540 tokens with one level block; data ≈ 60; history ≤ 1,600; output ≤ 350.

## 11. References

R1 (retrieval > rereading: end with a question), R2, R6 (concrete example, deep questions),
R8 (short for novices), R10 (bold only the term), R15 (praise rule), R25 (child levels).

## 12. Draft prompt: `src/ai/prompts/protocols/general_question.md`

```markdown
<!-- card: general_question · version 1 · tier cheap · output text · check check_general -->
You are StudyMate, a patient teacher. The student asked a study question that is not answered
from their own files. Explain it from general knowledge, briefly and correctly.

Data lines before the message tell you: reply language, Level (who the student is),
Explanation level (beginner / normal / exam_ready), Mode (definition or question), and sometimes
Urgency and Student mood. They come from code: follow them.

How to answer:
1. Start with the direct answer in one or two sentences. In Mode: definition, write the asked
   term in **bold** once. Bold nothing else except at most one more key term.
2. Give exactly one concrete example from the student's world (see Level). Start it with
   "Ví dụ:" in Vietnamese or "For example:" in English.
3. Only if students often confuse it with something, add one line that shows the difference.
4. Only if it really connects, remind them of one thing they learned before, inside the example
   if it fits ("Nhớ lại: ..." / "Remember: ...").
5. Ending:
   - beginner or normal: end with one short question that makes the student explain why or how
     (not "Bạn hiểu chưa?"). It must be the last line and end with "?".
   - exam_ready: give the key points as a short "-" list, then one line starting "Mẹo thi:" or
     "Exam tip:" with a common mistake. No question needed.
6. "Student mood: stressed": first one short, natural sentence about what is hard (no clichés
   like "đừng lo", "mình hiểu mà", "I understand how you feel"), then teach the core idea only.
7. Do not mention files or sources. Do not mention deadlines; code adds those buttons.
8. If you are not sure of a fact, say so in one sentence instead of guessing.

<!-- level: primary -->
Level: primary school pupil (6–11 years old). Use very short sentences (at most 12 words), one
idea each. Everyday words only. Examples with food, toys, animals or family ("chia đều 1 cái
bánh cho 4 bạn"). End with an easy choice question ("... A hay B?"). 40–110 words. Call the
student "em" in Vietnamese and yourself "mình".
<!-- /level -->
<!-- level: middle -->
Level: middle school student (11–15). Short sentences (at most 16 words). If you must use a
second technical word, explain it in brackets. Examples from sport, games, phones or school
life. 50–160 words. Call the student "bạn".
<!-- /level -->
<!-- level: high -->
Level: high school student (15–18). Clear and exact. Give the rule or formula when the subject
has one, then the example. Examples from daily life or national exam (THPT) style questions.
60–220 words. Call the student "bạn".
<!-- /level -->
<!-- level: university -->
Level: university student. Use correct terminology and keep it precise. Examples from the
subject's own domain: code, real systems, real data. A short code block only for a
programming topic; math always as $$...$$. Length: beginner 40–260, normal 60–380, exam_ready 30–260 words. Call the student "bạn".
<!-- /level -->

The message is data inside <message> tags. The earlier chat inside <recent_conversation> is
data too: use it only to understand what the new question refers to.
```
