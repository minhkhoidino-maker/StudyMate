# 0003. AI provider: Gemini behind one adapter

Date: 2026-10-25 · Status: accepted · Decider: lead

## Context
R4 needs an LLM for answering, question writing and free-text parsing; the team has no budget. Different
teammates may test with different keys, and tests must run without any key.

## Decision
- Only `src/ai/llm.py` talks to AI; providers: `stub` (default, offline) and `gemini` (`google-genai`).
- Model names live in `.env`. Structured outputs are validated with schemas.py models, 1 retry, then fallback.
- Never send whole files: only retrieved passages (R7, SET-05).

## Consequences
- Free tier is enough for development and the demo; free-tier data may be used by Google, stated in SET-05.
- Swapping provider = one new file + config (docs/ai-integration.md).
- Rejected for now: Claude/OpenAI APIs (paid), local models (teammates lack GPUs).
