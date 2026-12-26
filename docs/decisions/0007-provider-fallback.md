# 0007. Several free AI providers, tried in order

Date: 2026-11-20 · Status: proposed (lead asked for a fix for running out of free quota) · Decider: lead

## Context
[ADR 0003](0003-ai-provider.md) picked Gemini alone. Its free tier has since been cut hard: about
20 requests a day on Flash and 500 on Flash-Lite (third-party readings of AI Studio, Oct 2026; the
exact number is on the AI Studio rate-limit page). One class demo can use that up, and then every
AI feature falls back at once. The lead first suggested MCP; MCP lets an outside AI app use
StudyMate's data, but it does not give the website's own chat an AI, so it does not fix this.

## Decision
- `LLM_PROVIDER` may list several providers, e.g. `groq,mistral,gemini`. `src/ai/fallback.py` tries
  them in order; the first answer wins. One name behaves exactly as before.
- New providers through one file, `src/ai/openai_compat.py` (plain HTTP via `httpx`, no new SDK):
  `groq` (default model `openai/gpt-oss-120b`), `mistral` (`mistral-small-latest`), and `openai`
  for any other OpenAI-compatible endpoint (OpenRouter, OmniRoute, a local Ollama).
- Any provider error (429 quota, 5xx, timeout, wrong key) moves on to the next provider; the failed
  one is tried last for `LLM_COOLDOWN_S` (60 s). A provider without a key is left out; with no
  key at all, the offline stub answers instead of every request failing.
- Images go only to providers that read images (Gemini). Embeddings always come from the first
  provider that has them and never fall back: vectors of two providers cannot be compared, so a
  failure means keyword search, as today.

## Consequences
- Free quota adds up across providers (Groq ≈ 1,000 requests / 200K tokens a day on gpt-oss;
  Mistral's free plan is limited per second and per month). Numbers change; check each console.
- Mistral's free plan, like Gemini's, may use requests for training: the R7 / SET-05 rule (only
  retrieved passages and the question are sent) still applies to every provider.
- Answers can differ slightly by provider; `eval/run_eval.py` should be rerun per provider.
- `httpx` moves from dev to runtime dependencies (it was already installed for tests).
- the engineering rules still names Gemini only; the lead updates it if this ADR is accepted.
- Rejected: MCP as a quota fix (see Context); OmniRoute as a required extra server (harder to
  deploy and explain); OpenRouter free models as the main provider (50 requests a day). Both stay
  usable through the `openai` provider.

## Update 2026-11-23 (Khoa)
Two more named providers, so the team can add free quota without using the single `openai` slot:
`openrouter` (`OPENROUTER_API_KEY`; an empty `OPENROUTER_MODEL` picks the strongest `:free`
model by name, read once per key) and `cloudflare` (Workers AI, `CLOUDFLARE_API_TOKEN` +
`CLOUDFLARE_ACCOUNT_ID`, default `@cf/meta/llama-3.3-70b-instruct-fp8-fast`; no `response_format`,
the prompt asks for JSON and the answer is still validated by Pydantic). OpenRouter stays a
fallback, not the main provider, for the reason above. Checked with real keys on 2026-11-23: popular
free models often answer 429, so the free model is picked by rank **and** a test call (up to 5 tried).

## Update 2026-11-24 (Khôi, review of PRs #16–#25)
The free model of `openrouter` / `github` is now chosen the first time that provider is actually
asked, not when the client is built: a `FallbackClient` builds every provider for each chat
message, so a busy provider used to cost a model list and up to 5 test calls before the first
provider was even tried. The test calls are counted in `RequestLog.llm_calls` (R4), and the
chosen model is remembered per key (`openai_compat.reset_picks()` clears it in tests).

## Update 2026-11-25 (Khoa)
OpenRouter's free models answer `400 Request path cannot be relayed` for about half of the
requests, at random: the same request sent again then works (tried 2026-11-25 on two models).
That error is now sent again up to `RELAY_RETRIES` (2) times, each retry counted in `llm_calls`;
other 400 errors are not retried. On the local app a run of 5 answers went from about half
failing to 4 of 5 answered. Groq's 8000 tokens a minute is still the limit a long chat reaches
first (seen as `429` in the log), and then the fallback moves to the next provider.
