# Teaching chat trace, 2026-11-28 (lead's live test, CHT-14 / CHT-17 / ADR 0016)

Branch `lead/cht-14-teaching-quality` (from `25f67a2`). Written by a Claude Code sub-agent for
Khôi (lead). No key, cookie or full file text is in this file; AI outputs are cut short.

## Setup

- Backend on :8111 with the lead's `.env` (copied into the worktree, deleted afterwards),
  throwaway DB and uploads under the worktree's git-ignored `data/`, `FRONTEND_ORIGIN=
  http://localhost:5261`; Vite on :5261. Free providers in `LLM_PROVIDER`: gemini, groq, mistral,
  openai, cloudflare, github, openrouter; hard tier = Anthropic `claude-sonnet-5-5` (default
  `HARD_LLM_MODEL`), `HARD_LLM_TOKEN_CAP=200000`, `LLM_TIMEOUT_S=20`.
- File: `KTDC_Slides Chuong 1_Kinh te hoc va nen kinh te (2).pdf`, 16 pages, Vietnamese slides,
  embedded pictures on 7 pages.
- Every AI call was recorded by a wrapper around `LLMClient.generate_text/generate_json/
  read_image` and `protocol_checks.run_*_card` (outside the repo): card, tier, provider that
  answered, prompt size, tokens, time, raw output (cut), the checks of each try, how the card
  ended (first / rewrite / fallback).
- Conversation replayed through `POST /api/v1/chat` as a guest (the guest has course CSC10014
  and the task "Week 4 problem set", like the lead's account), then once in the browser
  (Playwright, system Chrome, headless).

## Before the fixes (main at 25f67a2)

Run 1 (the replay script stopped after the second message; the lead's own transcript covers the
rest). `card` = the prompt, `provider` = who answered (`none` = every provider failed).

| step | card | tier | provider | prompt chars | secs | result | providers that failed |
|---|---|---|---|---|---|---|---|
| upload | read_diagram ×14 | cheap | none | – | 0.3–0.6 each | Gemini 429 (only Gemini reads images) | gemini |
| upload | analyze_file | cheap | groq | 3052 | 2.3 | ok (4 terms of pages 1–2) | |
| "teach me all about this file" | route | cheap | groq | 1908 | 1.1 | ok | |
| "I haven't learned it yet" | route | cheap | groq | 2185 | 1.1 | ok | |
| | **lesson_plan** | **hard** | none | 10338 | 31.7 | **hard-tier unreachable: ReadTimeout** (after 20 s) | groq 429, mistral 402, cloudflare 429, gemini 429, github/openrouter no model |
| | lesson_plan card | | | | | `fallback` = code plan from the 4 stored terms (topic "teach me all about this file", unit "kinh tế") | |
| | lesson_unit (teach) | cheap | none | 5701 | 1.8 | every free provider 429/402 | all 6 |
| | lesson_unit card | | | | | `fallback`: "**kinh tế**: quản lý hộ gia đình … **kinh tế học**: …" + "kinh tế?" | |

Run 2 (same script, a minute later): `analyze_file` also failed (all free providers over quota),
so there were no stored terms, the code plan was `None`, the lesson was dropped and every later
message got "The AI service is not available right now and nothing matched in your files."
(the guided tutor failed the same way). Pictures: 14 more `read_diagram` calls, 0 read.
"Plan my week around Week 4 problem set": plan preview (the level chip was already set in this
guest; see root cause 8).

### Root causes (evidence)

1. **Claude was called once per lesson and always cut off.** The hard tier used the shared
   `LLM_TIMEOUT_S=20`; a plan takes Claude 37 s (measured after the fix). Trace: `ReadTimeout`
   in both runs. The client hung up, so the console showed no finished request.
2. **Every other teaching turn was "cheap"** (lesson_unit, unit_quiz, cram_turn, solve_turn on
   `ctx.llm`), and every free provider was over quota (429 / 402) → the code fallbacks.
3. **The fallback pretended to teach**: `plan_from_cheat_sheets` built "1 part, 2 steps" from the
   cheat-sheet terms, which `analyze_file` takes from pages 1–2 only; the turn fallback printed the
   definitions and `f"{term}?"`; the quiz fallback reused those `term?` questions.
4. **The plan only saw the top 16 search hits** for the raw request ("teach me all about this
   file"), never an outline of the 16 pages.
5. **The checks rejected good output**: `check_unit_plan` failed a whole plan for one wrong page,
   a definition in English next to a Vietnamese passage (`definition_supported`), a missing
   example or a third check question; `check_lesson_unit` failed a turn for a missing bold term,
   citation or "For example" per term, and `detect_language` called any text with one
   Vietnamese letter "vi", so an English turn naming "kinh tế học" failed `language`.
6. **Every in-lesson message was an answer**: "explain in detials for me" and "bạn có thể giải
   thích kĩ hơn" counted as attempts 1 and 2 (same fallback text, then the quiz), so "turn to the
   next part" found the last step done and `_finish_lesson` ended the 1-part lesson.
7. **Language**: the fallback text is the file's Vietnamese; "Go to: bàn tay vô hình" has
   Vietnamese letters, so `conversation_language` switched to Vietnamese.
8. **Small texts**: the recap used `unit.goal or first step title` (both "kinh tế" → "kinh tế:
   kinh tế"); the revisit task used `_topic(raw message)`; `refresh_level` ran on every route, so
   a planner message could get "I think you're at university level … Is that right?".
9. **Pictures** only went to Gemini (`FallbackClient._raw_image` readers = Gemini): 28 tries, 0
   read.

Found while verifying the fix: a 6000-token answer cap was used up by Claude's thinking and cut
the plan mid-JSON (`Invalid JSON: EOF … column 3083`, 9.2k in + 6k out per try, twice per
call), and an unavailable plan was asked again on every later message: two calls cost 61k
tokens. Both are fixed (below).

## What changed (per item of the brief)

1. **Tier routing + visibility** (ADR 0016 update): all teaching cards call `_hard_llm(ctx)`;
   the hard tier has `HARD_LLM_TIMEOUT_S=180`, `HARD_LLM_MAX_TOKENS=16000`, `HARD_LLM_EFFORT=low`,
   `HARD_LLM_THINKING=between_tools` (dropped automatically if a model refuses it); a cut answer
   fails at once. `Response.ai_calls` (schema v1.21) → "Why this answer?" shows step, provider,
   tier and fallback per call.
2. **Plan from the whole file**: `<outline>` (one line per page + its pictures,
   `library.service.file_outline`), stored key terms/summary, the first passage of every page;
   `repair_unit_plan` fixes pages/ids/repeats instead of throwing the plan away. No AI plan =
   "The AI is not available right now … Try again" (no code plan any more); asked again only on
   "Try again" or a diagnostic chip.
3. **Real teaching**: `lesson_unit` v3 (explain for the level, everyday example, link to earlier
   steps, one thinking question; definitions only in the key-terms box). Only empty / HTML /
   wrong language / leaked answer / far too long trigger the rewrite; style rules are notes.
4. **In-lesson moves**: rules (`teaching.rule_move`) then the `lesson_move` card: deeper,
   simpler, example, next (part), back, go to, quiz, side question, answer.
5. **Language**: replies follow the student's language; `dominant_language` and
   `conversation_language(ignore=lesson terms/titles/file names)`; recap without "X: X"; revisit
   task named after the plan's title.
6. **Pictures**: `get_llm(vision=True)` = Gemini then Claude (`image_url` data URI, ≤1024 px)
   for PDF/PPTX/DOCX figures, photo notes and exam photos.
7. **Level check** only where teaching starts (explain/retrieval/fallback, no running lesson).

## After the fixes

### Upload (first after-run): pictures read by Claude

14 pictures extracted (cap 3 per page) and **14 read** by the hard tier after Gemini's 429
(12.8k in + 3.6k out, 48 s in total): figure chunks on pages 1, 2, 10, 11, 14, 15, 16 (e.g.
"Sơ đồ: Các loại nền kinh tế và ba câu hỏi kinh tế cơ bản", "Biểu đồ trục tọa độ (Food theo
Clothes)", "Infographic: TỔ HỢP NHÀ MÁY VINFAST"). The file: 16 pages, 28 text chunks + 14
figure chunks, 0 flagged.

### Verification run (same PDF, new conversation, real Claude)

| message | card | tier | provider | prompt chars | tokens in+out | secs | checks |
|---|---|---|---|---|---|---|---|
| "teach me all about this file" | route | cheap | groq | 1908 | 765+203 | 1.2 | diagnostic chip |
| "I haven't learned it yet" | lesson_plan | hard | anthropic claude-sonnet-5-5 | 14233 | 8846+5242 | 37.3 | first try, no blocker |
| | lesson_unit:teach | hard | claude | 5460 | 2033+467 | 4.8 | first; note terms_bold |
| "Go to: Defining economics and scarcity" (tree) | lesson_unit:teach | hard | claude | 8559 | 3327+635 | 5.6 | first; notes length, terms_bold |
| "explain in detials for me" | lesson_unit:deeper | hard | claude | 9933 | 3759+752 | 7.6 | first; note length |
| "bạn có thể giải thích kĩ hơn được không" | lesson_unit:deeper | hard | claude | 11535 | 4327+1136 | 9.4 | first (Vietnamese) |
| "turn to the next part" | lesson_unit:teach | hard | claude | 12076 | 4645+576 | 5.8 | first; part 2 step 1 |
| "Plan my week around Week 4 problem set" | parse_tasks | cheap | groq | 1211 | 808+233 | 1.5 | plan preview, no level text |
| browser: "can you give me an everyday example?" | lesson_unit:example | hard | claude | 13355 | 5029+529 | 5.6 | first |
| browser: "next step" | lesson_unit:teach | hard | claude | 13525 | 5186+493 | 5.3 | first |

No rewrite and no fallback was needed on any hard call. The lesson tab: **"Chapter 1:
Economics and the economy", 4 parts, 11 steps, 165 min**: What economics studies (Origin of
'economy', Defining economics and scarcity, Questions economics asks) · Ten principles:
decisions and interaction (Thinking at the margin, Trade and specialization, When government can
help markets) · How the economy works (Inflation and money, Circular flow of the economy) ·
Trade-offs and the PPF (Scarcity and trade-off, Increasing opportunity cost, The PPF and economic
models).

Browser "Why this answer?" after "next step" (UI in Vietnamese): `AI trả lời — lesson_unit:teach:
anthropic claude-sonnet-5-5 · tầng thông minh`, checks `protocol:file_lesson, lesson_unit:first,
lesson_turn:teach, lesson_unit, lesson_unit:note:terms_bold`.

## Before / after (excerpts)

| message | before (lead's test / trace) | after (verification) |
|---|---|---|
| "I haven't learned it yet" | "Part 1/1 · Step 1/2 · kinh tế · ~20 min"; key terms kinh tế, gia đình, xã hội, kinh tế học; the same definitions as lines; "kinh tế?" | "This lesson has 4 parts, about 165 minutes." Part 1/4, step 1/3 "Origin of 'economy'"; key terms **Kinh tế (Economy)**, **Gia đình (household)**; "The term **kinh tế** (economy) derives from the Greek *oikonomia* … [KTDC_Slides Chuong 1, p. 1] … For example, imagine your family has a fixed monthly income to share between rent, food and school fees … Why do you think the file calls a household a "small society" when it explains the word "economy"?" |
| "Go to: bàn tay vô hình" | one Vietnamese definition + "bàn tay vô hình?" | (English, tree jump) "The last step showed that a household and a society both have to manage resources. This step names what economics studies …" with **kinh tế học** (economics), **nguồn lực** (resources), **tính khan hiếm** (scarcity) and a 2-hours-and-pocket-money example |
| "explain in detials for me" | the same definition again + quick check "kinh tế?" | "Let's go one level below the definition and look at *why* scarcity forces choice … **A second, more detailed case.** … a bakery … **One misconception, explained.** Many students think scarcity applies only to the poor …" |
| "bạn có thể giải thích kĩ hơn được không" | the same definition again | (Vietnamese) "Ở lượt trước ta đã nói *tại sao* khan hiếm buộc phải chọn. Giờ ta đi sâu vào hai điểm còn lại: khan hiếm khác gì với "thiếu thốn", và "hiệu quả" thật sự nghĩa là gì …" |
| "turn to the next part" | lesson ended; revisit "Review: teach me all about this file"; recap "kinh tế: kinh tế" | Part 2/4, step 1/3 "Thinking at the margin": **con người duy lý** (rational people), **cận biên** (margin), the one-more-study-hour example, "why would a rational person ignore their total past costs …?" |
| "Plan my week around Week 4 problem set" | plan preview + "I think you're at university level … Is that right?" | plan preview only |

## Claude tokens (hard tier)

| run | tokens (in + out, as counted by the app) |
|---|---|
| probes (image_url, reasoning_effort, thinking fields) | ~1.1k |
| before-run lesson plans (2, cut off by the client at 20 s) | not counted by the app; Anthropic may bill the part generated |
| first after-run: 14 pictures | 16.4k |
| first after-run: 2 lesson-plan calls cut at the 6000-token cap (4 tries) | 61.0k |
| verification (plan + 5 turns) + browser (2 turns) | 47.0k |
| **total counted** | **~125.5k** |

## Left open

- Teaching turns are often longer than the level's word range (320 for university); it is a
  note, not a rewrite, to save tokens. Tighten the card if the lead wants shorter turns.
- `HARD_LLM_THINKING=between_tools` is Sonnet 5.5's "no extended thinking" mode; another model
  that refuses it gets the request again without it (one extra call, then remembered).
- Free providers were all over quota during the trace, so the cheap-tier paths (route, level
  guess, file tags) mostly failed or fell to rules; they were not re-measured.
