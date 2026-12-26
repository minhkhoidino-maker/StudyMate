---
tags: [plan, ai]
---
# AI usage (API key)

> [!quote]- Your original draft text (kept as you wrote it)
> To help algorithms on there task or takeover one task
> List(will not be sort):
> 1. Refine asset: behind the UI, Ai will make plan go from checking, understanding, changing, organizing, reverse thinking and completing the content in the asset
> 2. Help organize and connect each asset in one book(this feature not allow AI to change the content inside assets but just reposition them).
> 3. Help to make parameter for evaluation algorithms whether the asset is hard/long or not.
>
> AI when work should have a small default description of what its going to do/change but do not limit the power of AI(make it a creative worker with full potential and not a hard code)

## AI's place in StudyMate
AI **helps algorithms or takes over one task**; it does not run the app ([[About me and the project]] — the old version was graded "bad product" for being an AI wrapper). Algorithms go first wherever they can ([[Global rules]]).

## Which AI
**Claude is the main AI** (decided 2026-12-10). Today the default is Gemini (`src/ai/gemini.py`) with OpenAI-compatible providers and the student's own key (`src/auth/ai_key.py`, providers incl. Anthropic). The student's own key stays allowed. The executing Claude checks the current Claude models and API before switching (`src/ai/llm.py` is the place providers plug in).

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> - A new provider `src/ai/anthropic.py` plugs into `src/ai/llm.py` (the only file that talks to AI).
> - **Claude Haiku 5.5** for quick, cheap jobs: AI referee checks, polishing questions, understanding butler commands.
> - **Claude Sonnet 5.5** for long writing: lectures, web courses, refining assets.
> - Gemini and the `stub` provider stay as fallback and for tests.
> - Check the current model names and prices before building.

## Everything AI does
| # | Job | Limits | Where |
|---|---|---|---|
| 1 | **Refine an asset**: plan → check → understand → change → organize → reverse thinking → complete the content | protected assets are refined as a **copy** | [[Lecture]], [[Book]] |
| 2 | **Help organize and connect** assets in a Book | **may only reposition**, never change content | [[A02 Organize and connect]] |
| 3 | **Help make parameters** for the hard/long evaluation | kept only if they predict real time/scores better | [[A01 Asset measurement]], [[A10 Rating blend]] |
| 4 | **Check every algorithm result** when available | AI's kept only when measurements say it is better; both logged, hidden from the user | [[AI checking of algorithm results]], [[A17 AI referee]] |
| 5 | **Lecture**: personalized lecture, highlight what the user doesn't understand, explain in the AI column, create/refine/connect assets | writes only the gaps the algorithm finds | [[Lecture]], [[A12 Lecture pattern]] |
| 6 | **Web course** when the user has no file | search results only, cited | [[Q1 Information]], [[A13 File to Book conversion]] |
| 7 | **OCR help** for images the OCR algorithm gives up on | no "AI only" option | [[A03 OCR and image understanding]] |
| 8 | **Refine generated questions** | must pass the same checks | [[A07 Question generation]] |
| 9 | **Help link unlinked tasks** | must name an existing Book/asset | [[A06 Task understanding]] |
| 10 | **Answer study questions** in the butler: from the user's Books with citations, general questions, web search | Book answers from retrieved passages | [[Chat module]], [[A19 Chat context retrieval]] |
| 11 | **Create assets from a chat** | **only when the user commands it** | [[Asset]] |
| 12 | **Butler**: understand commands (schedule, settings, summaries, content), describe the plan, read the user's own-words confirmation | picks actions from a fixed catalogue only; the algorithms do the work; live edit with Stop + undo | [[Chat module]], [[A20 Butler commands]] |
| 13 | **Guided solving hints** in the Lecture module | hint stage must not reveal the full answer | [[Lecture]], [[A12 Lecture pattern]] |

## How AI should work
- Before acting, AI shows a **small default description of what it is going to do/change** (your rule).
- Do **not** hard-code AI into narrow templates: it is a **creative worker with full potential** — the limits are only the ones in the table above.
- When AI is not available (no key, quota used up), the algorithms work alone ([[Global rules]]).

## Existing code
`src/ai/` (`llm.py`, `gemini.py`, `openai_compat.py`, `fallback.py`, `stub.py`, prompts in `src/ai/prompts/`), the student's own AI key (`src/auth/ai_key.py`) and AI usage logs (`src/auth/ai_usage.py`, Settings → AI usage).
