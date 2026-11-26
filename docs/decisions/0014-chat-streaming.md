# 0014. Chat answers appear while they are written (Server-Sent Events)

Date: 2026-11-26 · Status: proposed (Khoa, chat owner) · Decider: lead

## Context
`POST /chat` returns only when the whole answer is ready. With free models that is 3–15 s of a
"thinking" mascot and then a wall of text; on a slow provider the student cannot tell whether the
app is stuck. The chat checks every explanation against the chat protocol and rewrites it once when
it fails (`compose_answer`), so a streamed first draft can differ from the stored answer.

## Decision
- **New endpoint `POST /chat/stream`**, same body as `POST /chat`, answered as Server-Sent Events
  (`ChatStreamEvent`, schema v1.14): `status` (understanding, searching_files, searching_web,
  writing) → `delta` pieces → optional `replace` → `done` with the same `Response` as `POST /chat`.
  `POST /chat` stays for eval scripts and tests. Rate limit and a missing conversation fail as
  normal JSON errors before the stream starts.
- **The pipeline stays synchronous.** It runs in a worker thread with its own database session and
  reports into a queue (`src/chat/stream.py`), so routing, safeguards, checks and storage are the
  same code for both endpoints. If the browser leaves, the answer is still stored.
- **Providers:** `LLMClient._raw_stream` (default: the whole answer as one piece). OpenAI-compatible
  services use `"stream": true` with `stream_options.include_usage` (tokens still counted for
  SET-05); a service that refuses (400) answers the normal way. Gemini uses
  `generate_content_stream`. The stub yields word by word, so tests cover the stream.
- **Fallback:** the next provider is tried only while nothing was sent yet. A provider that drops
  in the middle raises, and the handler's usual fallback text replaces the half answer.
- **Only the first free-text answer of a request streams** (`LLMClient.on_text` is cleared after
  it). Routing and other JSON calls never stream. When the checks rewrite the answer, the rewrite
  is not streamed: a `replace` event swaps the text in place, then `done` follows.
- **Frontend:** `apiStream` in `api/client.ts` reads the stream with `fetch` (not `EventSource`,
  which cannot POST); `useSendMessage` keeps its API and adds `live` {step, text}. The thread
  shows the step text, then the answer growing in a Markdown bubble, and scrolls with it only
  while the student is near the bottom.

## Alternatives
- **Status only** ("Searching…", "Writing…", then the whole answer): no provider change and no
  `replace`, but the student still waits for the full answer.
- **WebSockets:** two-way, which the chat does not need; harder to proxy and test.
- **Stream every draft:** the student would read text that then disappears; one `replace` is easier
  to follow.

## Consequences
Measured once on the local app with Groq (2026-11-26): the "understanding" step showed after
0.8 s, the first words after 3.0 s and the whole 980-character answer at 3.4 s, so with a fast
model the gain is the visible steps more than the time; it grows with slower models and longer
answers, which was not measured yet. In the browser a 920-character answer grew in 18 visible
steps. Action cards, supporter replies
and code-made answers still arrive at once (they are short or not free text). Streaming through
Gemini, OpenRouter and Cloudflare is written but was not tried on the real services yet.
