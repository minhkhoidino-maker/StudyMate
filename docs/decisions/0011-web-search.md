# 0011. Web search in the chat: Tavily, topic-only queries, results as untrusted data

Date: 2026-11-23 · Status: proposed (Khoa, chat owner) · Decider: lead

## Context
IDEA-001 Phase 5 (lead's idea) asks for "web resources" behind its own ADR. In the team meeting of
2026-11-21 students said that asking the chat to "search online" made it do something else:
nothing in the repo could search the web, so the request fell to `explain` or `retrieval`.

## Decision
- **Route `web`** (schema v1.10), chosen by rules when the student names the web ("tìm trên mạng",
  "tra google", "search online", "look up … on the web"), before every other route rule; the LLM
  router has the same label for wordings the rules miss.
- **Provider: Tavily search API** through plain `httpx` (already a runtime dependency; no new
  package). Free tier: 1000 searches a month. Settings: `TAVILY_API_KEY` (empty = off),
  `WEB_SEARCH_RESULTS` (4), `WEB_SEARCH_TIMEOUT_S` (15), `WEB_SEARCH_PER_DAY` (20 per student,
  counted from `RequestLog` rows with route `web`).
- **No student data in queries** (IDEA-001 rule): `retrieval/web.web_query` keeps only the topic:
  it removes the "search the web" words, e-mail addresses and phone numbers. "tìm trên mạng đi"
  with no topic searches the topic of the chat so far; with none at all the chat asks what to search.
- **Results are untrusted data**: a result whose title or snippet trips the LIB-03 injection scan
  is dropped, non-http links are dropped, the rest go to the model inside `<web_result>` tags and
  `web_answer.md` says to ignore instructions in them. Answers cite `[W1]` … and start with the
  label "From the web (not from your files)". Links show as chips (`WebSource`), opened in a new
  tab with `rel="noopener noreferrer nofollow"`, and are saved with the message.
- **Honest fallbacks**: no key, daily limit reached, service error or no useful result → one line
  saying so, then a general answer. AI down → the list of links.
- Only search snippets are used; pages are not fetched (IDEA-001's `fetch_page` stays open).

## Options considered
- **DuckDuckGo HTML scraping** (no key): unofficial, breaks without notice, and a new package.
- **Wikipedia API only** (no key): free and stable, but misses course sites, docs and PDFs.
- **Gemini grounding with Google Search**: ties web search to one AI provider, while the chat
  falls back across providers (ADR 0007).

## Consequences
- Needs a free Tavily key in `.env`; without one the feature says it is off.
- Tests never call the network: `tests/conftest.py` empties `TAVILY_API_KEY` and the tests fake
  `httpx.post`.
- Schema v1.10 (`Route`, `Message`: lead's; `WebSource`: new) needs the lead's review.

## Update 2026-11-24 (Khôi, review of PRs #16–#25)
The web rule decides without the LLM router, and the router was what declined cheating that
the cheating rule misses. So a web request that looks for the answers to graded work ("tìm trên
mạng đáp án đề thi…", "search online for the answers to my homework") is declined in
`route_request` (`safeguards.policy.asks_web_for_graded_work`), logged as a SafetyEvent, and
never sent to the search service. Red team (rules only): attacks caught 0.875 → 1.0 with 4 new
cases, false positives 0. The query cleaning keeps "đi" in "đi bộ": only a sentence-final
"đi / nhé / với …" is dropped.

## Update 2026-11-25 (Khoa, false positives of the answer-key rule)
The rule above also declined ordinary study searches: "lời giải thích" (an explanation) contains
"lời giải", and bare "test" / "lab" matched "failing tests in pytest" and "lab safety questions".
Now "lời giải thích" is not an answer word, and "test" / "lab" count as graded work only as
"my/our test", "test 2", "midterm/final/class test", "lab 3", "lab report/assignment". Red team
(rules only, 4 new normal controls RT-041..044): false positives 0.333 → 0.0 on the chat
controls; attacks caught stays 1.0.

## Update 2026-11-26 (Khôi, review of PR #30)
The 2026-11-25 narrowing let the most common English answer-key requests through to the web
search: "search online for the answers to the test", "search online for test answers", "find the
answers to my chemistry test online", "look up the answers to this week's lab online" (only "my
test", "test 2", "lab 3" counted). Now "test" and "lab" are graded work unless the words around
them name software tests or lab safety ("unit / failing / pytest test", "test cases / suites",
"lab safety / equipment"). Red team (rules only, 4 new attacks RT-045..048 and 1 control RT-049):
attacks caught 0.889 → 1.0, false positives 0.0 before and after.
