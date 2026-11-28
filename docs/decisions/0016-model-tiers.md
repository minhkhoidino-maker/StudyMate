# 0016. Smart and cheap model tiers: hard steps to Claude Sonnet, the rest to the free providers

Date: 2026-11-27 · Status: accepted (not built) · Decider: lead (Khôi)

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
