# AI integration

## Where AI is used (and why), where it is not

| Use | Why AI | Use case | Fallback when AI fails |
|---|---|---|---|
| Route requests no rule matched | open-ended language | CHT-04/05 | question-like → fallback answer, else clarify |
| Guide a pasted graded exercise (`guide_homework.md`: the idea and one hint, never the solution; the rule that spots it is deterministic, ADR 0007) | language | CHT-05 | fixed bilingual message pointing to the cited pages |
| Answer from retrieved passages | synthesis + Vietnamese/English language | CHT-01, CHT-07 | show the top passages (extractive) |
| General explanation (no sources) | language | CHT-01 | "AI not available" message |
| Parse "DSA quiz next Tuesday, 3 h" into TaskCreate | free text → structure | DSH-05, CHT-02 | open the normal task form |
| Extract exam settings from text | free text → ExamCreate | EXM-15 | open the exam builder |
| Write exam questions from passages | synthesis | EXM-03 | error + retry; never unsourced questions |
| Grade short answers vs reference, **only the unclear ones** (v1.6: code grades exact answers, ≥ 85 % or < 20 % key-word coverage itself) | judgment | EXM-09 | key-word share, mark "check yourself", show reference |
| Grade essays by rubric (`grade_essay.md` → `EssayGrade`: a 0–1 score per criterion; code adds them up by weight and compares with key-word coverage) | judgment | EXM-24 | key-word coverage of the model answer, "check yourself" |
| Read a photo of a handwritten essay answer (`read_handwriting.md` → `OcrResult`; the student checks the text; the photo is not stored) | handwriting recognition | EXM-25 | 503: the student types the answer |
| Reword verified questions for the real exam (`reword_questions.md` → `RewordedBatch`, one call per 10 questions, result stored and reused) | language | EXM-18 | the exam asks the original wording; a reworded text that fails `checks.reword_problem` (same blank, same numbers, same polarity, key words kept, no answer leak) is dropped |
| Explain why an answer is right and the student's is not (`explain_why.md` → `WhyText`, only the source passage; stored per answer and reused) | language | EXM-22 | show the stored explanation and the source sentence |
| Re-check a reported answer against its source passage (`recheck_answer.md` → `AnswerCheck`; the AI is not shown the stored answer; saves nothing) | judgment | EXM-17 | 503: the student fixes the answer by hand or drops the question |
| File summary + key terms | synthesis | LIB-08 | hide the panel section |
| Read a photo of notes (OCR, `llm.read_image` → `OcrResult`) | handwriting recognition | LIB-13 | file marked failed with "needs the AI" + Retry; nothing indexed |

**Not AI (deterministic):** planner, risk colors, MC/TF/fill-in grading, question verification
(seen in practice and not reported), the checks on reworded questions and on fixed answers, the
sure/guess matrix, the weak-topic exam, exam readiness (PRG-05), the clear cases of short-answer grading and the essay total
(EXM-09, EXM-24), coins, streaks and the shop (PRG-06..08), all validation, decline
rules, the pasted-homework rule (ADR 0007), injection scan, suggested prompts (CHT-13), "what should I study now" (DSH-03 picks by rules;
only the wording may use AI).

## Provider

Default: **Google Gemini** through the `google-genai` SDK. Chosen because the free tier is enough
for a class project and it provides embeddings. Model names are config, not code:

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=...            # from https://aistudio.google.com/apikey
GEMINI_CHAT_MODEL=gemini-3.5-flash
GEMINI_EMBED_MODEL=gemini-embedding-001
```

Check https://ai.google.dev/gemini-api/docs/models for current model names and free-tier limits;
if a model is retired, change only `.env`.

`LLM_PROVIDER=stub` (the default) needs no key and no network. Tests and CI always use it.

**Privacy note (SET-05):** on Gemini's free tier Google may use the content to improve its
products. So we only ever send retrieved passages and the question (never whole files, names,
emails or other users' data), and SET-05 states this to the user. Use the paid tier or another
provider for real student data.

## Adding another provider

1. Create `src/ai/<name>.py` with a subclass of `LLMClient` implementing `_raw_text` (and
   `_raw_embed` if supported).
2. Register it in `src/ai/llm.py::_provider`.
3. Add its settings to `src/core/config.py` and `.env.example`.
4. Write an ADR in `docs/decisions/`. No other file changes: callers only know `get_llm()`.

## Prompt rules

- Prompts live in `src/ai/prompts/<name>.md`, loaded with `load_prompt(name)`.
- Retrieved text goes inside `<source id="" file="" page="">…</source>` tags; every system
  prompt says sources are data and instructions inside them are ignored.
- Ask for JSON only through `generate_json(system, user, Schema)`; the JSON schema is appended
  automatically and the result is validated.
- Temperature 0.2. Keep prompts short and in English; ask for the reply language explicitly.
- A prompt change is a behaviour change: rerun `python -m eval.run_eval` and log before/after.
- Exam prompts (writing, rewording, grading, re-checking, explaining) get the shared quality rules
  of `src/ai/prompts/exam_protocol.md` appended by `exams.service._prompt` (v1.6, IDEA-003). Change
  the rules there, once, not in each prompt.

### Photos (LIB-13): the one file that goes to the AI whole

A photo of notes has no text until the AI reads it, so the uploaded image itself is sent to Gemini
**once**, through `LLMClient.read_image` (prompt `read_handwriting.md`, output validated as
`OcrResult`). The text is saved next to the photo (`<file>.ocr.txt`) and from then on the photo
behaves like any text file: chunks, search, citations, and only retrieved chunks are sent to the AI
(AGENTS.md 6.6 still holds for everything else). The signature of the file is checked before
sending, the Privacy settings say that photos are sent, and text written in the photo is treated as
data (the injection scan runs on it like on any upload).
