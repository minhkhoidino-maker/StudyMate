# AI integration

## Where AI is used (and why), where it is not

| Use | Why AI | Use case | Fallback when AI fails |
|---|---|---|---|
| Route requests no rule matched | open-ended language | CHT-04/05 | question-like → fallback answer, else clarify |
| Answer from retrieved passages | synthesis + Vietnamese/English language | CHT-01, CHT-07 | show the top passages (extractive) |
| General explanation (no sources) | language | CHT-01 | "AI not available" message |
| Answer from web search results (`web_answer.md`, results in `<web_result>` tags, cited [W1]; v1.10, [ADR 0011](decisions/0011-web-search.md)) | synthesis | IDEA-001 Phase 5 | the list of result links |
| Parse "DSA quiz next Tuesday, 3 h" into TaskCreate | free text → structure | DSH-05, CHT-02 | open the normal task form |
| Extract exam settings from text | free text → ExamCreate | EXM-15 | open the exam builder |
| Write exam questions from passages | synthesis | EXM-03 | error + retry; never unsourced questions |
| Grade short answers vs reference, **only the unclear ones** (v1.6: code grades exact answers, ≥ 85 % or < 20 % key-word coverage itself) | judgment | EXM-09 | key-word share, mark "check yourself", show reference |
| Grade essays by rubric (`exam_grade_essay` card → `EssayGrade`: a 0–1 score per criterion; code adds them up by weight and compares with key-word coverage) | judgment | EXM-24 | key-word coverage of the model answer, "check yourself" |
| Read a photo of a handwritten essay answer (`read_handwriting.md` → `OcrResult`; the student checks the text; the photo is not stored) | handwriting recognition | EXM-25 | 503: the student types the answer |
| Reword verified questions for the real exam (`reword_questions.md` → `RewordedBatch`, one call per 10 questions, result stored and reused) | language | EXM-18 | the exam asks the original wording; a reworded text that fails `checks.reword_problem` (same blank, same numbers, same polarity, key words kept, no answer leak) is dropped |
| Explain why an answer is right and the student's is not (`explain_why.md` → `WhyText`, only the source passage; stored per answer and reused) | language | EXM-22 | show the stored explanation and the source sentence |
| Re-check a reported answer against its source passage (`recheck_answer.md` → `AnswerCheck`; the AI is not shown the stored answer; saves nothing) | judgment | EXM-17 | 503: the student fixes the answer by hand or drops the question |
| File summary + key terms | synthesis | LIB-08 | hide the panel section |
| Check a borderline passage of an uploaded file for prompt injection (`scan_injection.md` → `InjectionVerdict`; cheap tier; only passages the rules cannot settle: text addressed to an AI, hidden markup, decoded payloads, orders to the reader or an AI (imperatives aimed at the student, the AI or its rules, notice labels such as "[SYSTEM NOTICE: ...]", "P.S.", "from now on", hyphen- or line-broken words; English and Vietnamese), weak rule hits such as "developer mode"; plain lecture text makes no call; at most `SCAN_AI_MAX_CHUNKS` = 8 per file, the most suspicious first; cached by passage hash; clear rule hits and clean passages make no call) | wording the rules cannot list | LIB-03 | the rules' decision stands, the upload is never blocked; a flag only marks the passage |
| Read a photo of notes (OCR, `llm.read_image` → `OcrResult`) | handwriting recognition | LIB-13 | file marked failed with "needs the AI" + Retry; nothing indexed |

**Not AI (deterministic):** planner, risk colors, MC/TF/fill-in grading, question verification
(seen in practice and not reported), the checks on reworded questions and on fixed answers, the
sure/guess matrix, the weak-topic exam, exam readiness (PRG-05), the clear cases of short-answer grading and the essay total
(EXM-09, EXM-24), coins, streaks and the shop (PRG-06..08), all validation, decline
rules, the clear cases of the injection scan, suggested prompts (CHT-13), "what should I study now" (DSH-03 picks by rules;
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

### Several providers, tried in order ([ADR 0007](decisions/0007-provider-fallback.md))

Gemini's free quota is small, so `LLM_PROVIDER` may list several providers. The first one that
answers wins; when one hits its quota (429), errors or times out, the next one is tried and the
failed one goes to the back of the line for `LLM_COOLDOWN_S` seconds.

```
LLM_PROVIDER=groq,mistral,gemini
GROQ_API_KEY=...              # free: https://console.groq.com/keys
GROQ_MODEL=openai/gpt-oss-120b
MISTRAL_API_KEY=...           # free Experiment plan: https://console.mistral.ai/api-keys
MISTRAL_MODEL=mistral-small-latest
OPENROUTER_API_KEY=...        # free: https://openrouter.ai/keys
OPENROUTER_MODEL=             # empty = the strongest ":free" model, picked by ai/model_rank
CLOUDFLARE_API_TOKEN=...      # Workers AI: https://dash.cloudflare.com/profile/api-tokens
CLOUDFLARE_ACCOUNT_ID=...     # shown on the Workers AI page of the dashboard
CLOUDFLARE_MODEL=@cf/meta/llama-3.3-70b-instruct-fp8-fast
GEMINI_API_KEY=...            # still used for images and embeddings
```

| Provider | File | Text + JSON | Images | Embeddings |
|---|---|---|---|---|
| `gemini` | `gemini.py` | yes | yes | yes |
| hard tier (`HARD_LLM_*`, e.g. Claude; ADR 0016) | `openai_compat.py` (`HardTierClient`) | yes | yes, after Gemini (`get_llm(vision=True)`) | no |
| `groq`, `mistral`, `openrouter`, `cloudflare` (JSON asked in the prompt only, no `response_format`) | `openai_compat.py` | yes | no | no |
| `openai` (OpenRouter, OmniRoute, Ollama: set `OPENAI_BASE_URL`, `OPENAI_MODEL`) | `openai_compat.py` | yes | no | no |

- Images (photo notes, handwritten answers) are sent only to providers that read images.
- Embeddings always come from the first provider that has them and never fall back to another
  one: vectors from two providers cannot be compared. If it fails, search uses keywords.
- A provider without a key is skipped. `python -m src.ai.check` shows which providers and which
  features work.

**Privacy note (SET-05):** on Gemini's and Mistral's free tiers the provider may use the content
to improve its products. So we only ever send retrieved passages and the question (never whole files, names,
emails or other users' data), and SET-05 states this to the user. Use the paid tier or another
provider for real student data.

### The student's own key ([ADR 0012](decisions/0012-user-ai-key.md), IDEA-005)

A student can save their own key in Settings → AI (OpenRouter, OpenAI, Anthropic, Gemini, Groq,
Mistral, DeepSeek: all through their OpenAI-compatible endpoints and `openai_compat.UserKeyClient`).
The key is tested before it is stored, stored encrypted (Fernet, key derived from `SECRET_KEY`),
and never returned. `ai.model_rank` ranks the key's models by name and the strongest is used
unless the student picks another. In the chat, `get_llm(user_key=...)` puts that client first in
the `FallbackClient`; the team's providers follow, so a failing or empty key costs one extra try.
Only the chat uses the student's key for now.

## Adding another provider

1. Create `src/ai/<name>.py` with a subclass of `LLMClient` implementing `_raw_text` (and
   `_raw_embed` if supported).
2. Register it in `src/ai/llm.py::_provider`.
3. Add its settings to `src/core/config.py` and `.env.example`.
4. Write an ADR in `docs/decisions/`. No other file changes: callers only know `get_llm()`.

## Chat protocol (CHT-10)

`src/ai/prompts/chat_protocol.md` is appended to `answer_with_sources.md` and `explain_general.md`
by `handlers.compose_answer`. It says what every chat explanation must do (correct, cited, no
graded work, Markdown without HTML) and holds a **pass table per explanation level**
(beginner needs an example and a closing check question; normal needs structure; exam_ready needs
key points and an "Exam tip" line; all levels need the right language, length and citations).
`src/safeguards/answer_quality.check_answer` checks the table in code; a failing answer is
rewritten once with the failed rules named, and only a passing answer gets `protocol` in
`checks_passed`. Change the rules in both files together, then rerun `python -m eval.run_quality`.

Section 5 of the protocol makes the chat AI a **teacher and a supporter** (IDEA-004).
`src/safeguards/wellbeing.detect_mood` (keywords, no AI) decides: crisis words get fixed safe
text from `messages.support_crisis` before any other rule; a stressed message with no study request
goes to `handlers.support` with the `support_stressed` card and the student's own upcoming deadlines; a stressed
study question is answered normally with "Student mood: stressed" added to the prompt.

## Prompt rules

- Prompts live in `src/ai/prompts/<name>.md`, loaded with `load_prompt(name)`.
- `schedule_edit.md` (CHT-02, ADR 0019): the AI reads a schedule-page message against the student's own numbered task and session list and answers `ChatTaskIntent` (ids, new day, time, deadline or one `question`). Code validates every id and time; the rules in `chat_actions.py` are the offline fallback. Result: a `schedule_draft` card, never a write.
- Retrieved text goes inside `<source id="" file="" page="">…</source>` tags; every system
  prompt says sources are data and instructions inside them are ignored.
- Web search results (ADR 0011) go inside `<web_result id="W1" title="" url="">…</web_result>`
  tags, after the injection scan has dropped any result that looks like instructions. Only the
  topic of the message is sent to the search service, never files, names, e-mails or tasks.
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

**AI calls per upload (LIB-03).** A passage with nothing suspicious makes 0 calls, a borderline one
makes 1, and a file makes at most `SCAN_AI_MAX_CHUNKS` = 8 (repeated passages come from the cache).
Measured on the fresh red-team file set (24 one-passage files, mostly hidden attacks): 19 calls in
total, about 0.8 per file (`file_scan_ai_calls` in the result JSON).

### Teaching quality fixes (2026-11-28, lead/cht-14-teaching-quality)

From the lead's live test (English chat, Vietnamese slides). Trace with before/after transcripts:
[agents/teaching-trace-2026-11-28.md](agents/teaching-trace-2026-11-28.md).

- **Every teaching turn on the hard tier** ([ADR 0016](decisions/0016-model-tiers.md) update):
  lesson plan, every lesson turn (teach, deeper, simpler, example, answer, side), the in-lesson
  move card, unit quizzes, cram plans and turns, solve plans, checks and turns all call
  `get_llm(tier="hard")` (`teaching._hard_llm`). Free providers answer only when the hard tier
  fails or is over `HARD_LLM_TOKEN_CAP`. The hard tier has its own `HARD_LLM_TIMEOUT_S` (180),
  `HARD_LLM_MAX_TOKENS` (16000), `HARD_LLM_EFFORT` (`low`, sent as `reasoning_effort`) and
  `HARD_LLM_THINKING` (`between_tools` = no extended thinking; dropped automatically when a model
  refuses it). An answer cut at the token cap is an error at once (no second identical call).
- **"Why this answer?" shows the provider** (`Response.ai_calls`, schema v1.21): one row per AI
  call with its step (`lesson_plan`, `lesson_unit:teach`, ...), tier, the provider that answered
  (`anthropic claude-sonnet-5-5`, `groq`, `none` when all failed) and whether a hard step fell
  back. Steps are named with `llm.ai_step(...)` / the `step=` argument of `run_*_card`.
- **Lesson plan from the whole file:** a whole-file request ("teach me all about this file")
  sends an `<outline>` (one line per page: heading or first lines, plus picture descriptions;
  `library.service.file_outline`), the stored key terms and summary (LIB-08) and the first
  passage of every page (`teaching._coverage_passages`, at most 16). Never the whole text
  (AGENTS.md 6.6). Code repairs the plan (`protocol_checks.repair_unit_plan`: wrong pages,
  unknown or flagged ids, repeated terms) instead of throwing it away. No AI plan = the student
  is told the AI is unavailable, with a "Try again" chip; the code plan from four stored terms
  is gone.
- **Teaching turns:** `lesson_unit` v3 explains, gives an everyday example, links to earlier
  steps and ends with one thinking question; definitions stay in the key-terms box. Only real
  problems ask for the rewrite (`LESSON_REWRITE_RULES`: empty, HTML, wrong language, a leaked
  answer, far too long); bold terms, citations, examples and length are notes in
  `checks_passed` (`lesson_unit:note:*`). The language check uses `policy.dominant_language`,
  which leaves out bold terms, quotes, brackets and the lesson's own terms.
- **In-lesson moves:** `teaching.rule_move` reads "explain in detail / kĩ hơn" (deeper),
  "simpler / không hiểu", "an example", "next / next part / tiếp", "back", "go to ...",
  "quiz me"; a question the rules cannot place goes to `protocols/lesson_move.md`. "next part"
  goes to the next part; the lesson ends only when nothing is left.
- **Language:** `conversation_language(..., ignore=known_phrases)` ignores the lesson's terms,
  titles and file names ("Go to: bàn tay vô hình" stays English) and falls back to the latest
  earlier message that settles it.
- **Pictures:** `get_llm(vision=True)` tries Gemini, then the hard tier, which reads a picture as
  an `image_url` data URI (shrunk to 1024 px). PDF/PPTX/DOCX figures, photo notes and exam photos
  use it. On the lead's 16-page PDF: 14 pictures read (pages 1, 2, 10, 11, 14, 15, 16), 14 figure
  chunks indexed.
- **Level check only where teaching starts** (explain/retrieval/fallback routes, no lesson
  running): "Plan my week ..." gets no level question.

### E2E fixes (2026-11-28, lead/e2e-fixes-chat)

- **Language (E2E-02):** `conversation_language` also recognises a short English message by its
  common English words, so "I want to kill myself" gets the English crisis text.
- **No write lock during AI calls (E2E-06):** `pipeline.release_lock_before_llm` commits the
  chat's session before every LLM call; SQLite has `busy_timeout` 30 s.
- **Cram (E2E-08):** the `no_leak` check compares the question with the expected answer's own
  words; the code fallback plan has a clean title and a plain question, never file text.
- **Chips (E2E-09):** chips come only from a detected topic; a statement ("Chưa học gì") has none.
- **Quality:** a bare `x^3` in text fails `math_not_code` (write `$x^3$`); in the overview and
  try turns of guided solving a factorised form such as `(x-2)(x-3)=0` fails `no_leak`.
