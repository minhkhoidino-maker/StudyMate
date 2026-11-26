# 0012. The student's own AI key: OpenAI-compatible only, tested before saved, encrypted

Date: 2026-11-23 · Status: proposed (Khoa, chat owner) · Decider: lead

## Context
In the team meeting of 2026-11-21 the lead asked to let users enter their own AI key, with a
table that recognises models by name to prefer the smarter ones, and a test table to compare them.
The team's free keys run out in demos (Groq 8000 tokens a minute; OpenRouter's free list lasted
37 minutes in the lead's test). IDEA-005 holds the idea.

## Decision
- **One client for every service**: OpenAI, OpenRouter, Anthropic, Gemini, Groq, Mistral and
  DeepSeek all offer an OpenAI-compatible endpoint, so `openai_compat.UserKeyClient` covers them
  with the existing httpx code. No new AI SDK.
- **Tested before it is saved**: `PUT /settings/ai-key` reads the key's `/models` list, picks the
  chosen model or the strongest one, and makes one tiny call. A key that fails is not stored, and
  the student sees the service's own short reason.
- **Model ranking by name** (`ai.model_rank`): a table of name patterns → score 0–100, plus a
  small bonus for newer versions; non-chat models (embeddings, speech, images) are left out. It is
  an estimate; `eval/run_models.py` measures real answers on the chat-quality cases.
- **Stored encrypted**: Fernet (`cryptography`, already installed with google-genai, now listed in
  requirements.txt), key derived from `SECRET_KEY`. Only the last 4 characters are ever shown.
  Changing `SECRET_KEY` makes saved keys unreadable; the app says so and asks for the key again.
- **Chat only, first in line**: the chat's `FallbackClient` starts with the student's client and
  keeps the team's providers after it. The client's name carries the user id, so a failing key
  "rests" (ADR 0007) only for that student. Exams, summaries and OCR still use the team's providers.

## Options considered
- **Native SDKs per service** (anthropic, openai, google): more features, three more packages,
  and three code paths to test.
- **Store the key in the browser only** and send it with every chat request: no server storage,
  but the key travels with every request and is lost on another device.
- **Pick the cheapest good model by default**: kinder to the student's wallet, but the meeting
  asked for the smartest. The student can choose another model in Settings.

## Consequences
- A smarter model is one paste away for students who have a key; nothing changes for others.
- The default (strongest) model may cost the student money; Settings says so.
- Schema v1.11 (table `user_ai_keys`) needs the lead's review.

## Update 2026-11-24 (Khôi, review of PRs #16–#25)
- The Fernet key comes from `SECRET_KEY`; with a published default anyone holding the database
  could read every saved key. So `PUT /settings/ai-key` is refused (`AI_KEY_SECRET_NOT_SET`)
  while `SECRET_KEY` is a default value, except when `APP_ENV=test`. Keys saved before keep
  working.
- Save, test and model switch call the provider, so they share a per-user limit
  (`AI_KEY_CHECKS_PER_HOUR`, default 10, `RATE_LIMITED`).
