# 0016. Smart and cheap model tiers: hard steps to Claude Sonnet, the rest to the free providers

Date: 2026-11-27 · Status: accepted, built (updated 2026-11-28) · Decider: lead (Khôi)

## Context
Every AI call today goes down the same free chain (ADR 0007: Groq, Mistral, Gemini, OpenRouter,
Cloudflare), or to the student's own key first in the chat (ADR 0012). Free models are fine for
explaining, rewording and summing up, but the teaching protocols of
[ADR 0018](0018-teaching-protocols.md) add steps where a weak model does real harm: a lesson plan
with wrong definitions, an essay graded unfairly, a student's solution checked wrongly, or a
rewrite after a failed check that fails again. Agent 1 labelled every step of every card **hard**
or **cheap** ([00-framework.md §7](../agents/agent1/protocols/00-framework.md) on Agent 1's branch
`worktree-agent-ac3b6d21a1ccbbe1e`; "Branch B" there).

## Decision
- **Two tiers.** Hard steps go to **Claude Sonnet** on the lead's key: building a lesson or unit
  plan, building a solve plan, essay grading, checking a student's solution, any rewrite after a
  failed check, and question supervision when the cheap pass is unsure. Cheap steps go to the
  free providers (or the student's key, ADR 0012): explanations, examples, rewording, summaries,
  questions phrased from slots, short offers.
- **Fallback.** When the hard tier is not configured, fails or is over its cap, the step falls
  back to the free list, and the answer records it (Agent 1 proposes the `checks_passed` value
  `"tier_fallback"`) so evaluation can compare the two.
- **No new package.** Sonnet is reached through the existing OpenAI-compatible client
  (`src/ai/openai_compat.py`, the same one ADR 0012 uses for Anthropic keys). Proposed interface:
  `get_llm(tier="hard" | "cheap")`; the final name is decided in the build PR.
- **Only `src/ai/llm.py` talks to AI services** (AGENTS.md 6.1). Unchanged. Cards never say which
  model runs them; the tier is in the card's header comment.
- **Spending cap.** A setting caps what the hard tier may spend; while the lead is testing there
  is no limit. The setting's name and unit are decided in the build PR (proposed, not in
  `config.py` yet).
- **Order.** Built after the free-model branch is merged, so the free list it falls back to is
  the final one.

## Update 2026-11-28 (lead, after the live teaching test): every teaching turn is hard

The lead's test of the teaching chat produced only template text. The trace
([teaching-trace-2026-11-28.md](../agents/teaching-trace-2026-11-28.md)) showed Claude was
called only for the lesson plan and was cut off by the shared 20 s timeout (`ReadTimeout`)
every time, while every "cheap" teaching turn hit free providers that were all over quota.

- **When the hard tier is configured, every teaching turn uses it**: lesson plan, each lesson
  turn, the student's free-form requests inside a lesson (the `lesson_move` card), unit
  quizzes, cram plans and turns, solve plans, checks and turns, and every rewrite after a
  failed check. The free providers answer only when the hard tier fails or is over its cap
  (`checks_passed` keeps `tier_fallback`). Short general answers, routing, the level guess,
  file tags and summaries stay cheap.
- **Pictures**: the hard tier also reads images (OpenAI-compatible `image_url` with a base64
  data URI, shrunk to 1024 px a side), after Gemini, for diagrams, slide figures and photos.
- **Own limits**: `HARD_LLM_TIMEOUT_S` (180), `HARD_LLM_MAX_TOKENS` (16000), `HARD_LLM_EFFORT`
  (`low`) and `HARD_LLM_THINKING` (`between_tools`: no extended thinking; a 6000-token cap was
  used up by a thinking plan and cut it off mid-JSON). An answer cut at the cap fails at once.
- **Visible**: "Why this answer?" lists each AI call's step, tier, provider and fallback
  (`Response.ai_calls`), so the lead can see Claude answered without the Anthropic console.
- **Cost guard**: a failed lesson plan is asked again only on "Try again" or a diagnostic chip,
  never on every following message.

## Update 2026-11-29 (lead's request, through Khoa): Claude Haiku for everyday steps too

The lead asked for the everyday steps (chat answers, routing, planner, exams, library summaries)
to run on Claude Haiku as well, not only the teaching steps.

- **A new provider `anthropic`** joins the free list of ADR 0007. A machine that wants it puts it
  first: `LLM_PROVIDER=anthropic,groq,gemini`. Every cheap step then asks Claude first and falls
  back to the next provider when Claude fails or the key is missing, like any other provider.
- **Key and model:** `ANTHROPIC_API_KEY` (empty = `HARD_LLM_API_KEY`, the same Anthropic key) and
  `ANTHROPIC_MODEL` (empty = `claude-haiku-5-5`, the cheapest and fastest Claude). Like the hard
  tier, it sends no `temperature` and no `response_format`.
- **Off by default:** `config.py` keeps `LLM_PROVIDER=stub` and the hard tier on
  `claude-sonnet-5-5`; each `.env` decides. A machine may also set `HARD_LLM_MODEL` to Haiku to
  put the teaching steps on Haiku.
- **Visible:** "Why this answer?" shows `anthropic claude-haiku-5-5` for these calls; the usage
  page counts them under "Anthropic (Claude)".
- **Cost:** every message is paid; the free providers stay in the list only as fallback. The
  hard tier's `HARD_LLM_TOKEN_CAP` does not cover this provider.

## Options considered
- **One strong model for everything**: too expensive for a class project and slower for short
  replies.
- **Free models only**: the current state; it leaves the hard steps above to small models that
  change from call to call (ADR 0007).
- **The `anthropic` SDK**: one more dependency and a second code path, for features the
  OpenAI-compatible endpoint already covers.

## Consequences
- Cost guard from Agent 1's framework: one hard call per lesson plan (cached in the lesson state),
  one per solve plan, one per essay; at most one rewrite per turn.
- The lead's key is a secret: it goes in `.env`, never in the repo, the logs or a prompt.
- `eval/` needs cases that run the same card on both tiers; numbers only from real runs.
- Tests keep passing with `LLM_PROVIDER=stub` (AGENTS.md 6.10): the stub answers both tiers.
- AGENTS.md §2 still says "Google Gemini via `google-genai`" (already out of date since ADR 0007);
  the lead updates the stack row when this is built.
