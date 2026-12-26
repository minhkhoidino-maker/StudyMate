# Architecture

StudyMate follows the course's reference pipeline:
**request → understand → route → retrieve/compute → reason → verify → respond/act.**
AI is one component. Routing rules, the planner, grading by rule and every check are deterministic code.

## System context

```
 Student (browser)
        │  HTTP, cookie session
        ▼
 Web page (frontend/index.html + public/studio/api.js)
        │  /api/v1
        ▼
 FastAPI (src/)  ──►  SQLite file (data/studymate.db) + FTS5 index + uploads on disk
        └──►  AI provider, optional (only the passages a request needs, never whole files)
```

## Components (folder = component)

| Layer (reference architecture) | Component | Folder |
|---|---|---|
| User / client | Web page and its API adapter | `frontend/` |
| Input understanding | Data shapes, validation, injection scan | `src/models/`, `src/safeguards/` |
| Orchestration | Routing of a message; the Butler's plan → confirm → act | `src/orchestrator/`, `src/chat/`, `src/butler/` |
| Capability: algorithms | Planner, question picker, mastery, stars, grading by rule | `src/planner/`, `src/practice/`, `src/progress/`, `src/exams/` |
| Capability: knowledge | Courses, Books, cards, file splitting, reading pictures, lecture order | `src/courses/`, `src/books/`, `src/lecture/` |
| Capability: retrieval | Original files, passages, search | `src/library/`, `src/retrieval/` |
| Capability: AI | Provider chain, prompts; second opinion on unsure results (A17) | `src/ai/`, `src/referee/` |
| Data & tools | Database, files, settings, accounts | `src/db.py`, `src/core/`, `src/auth/` |
| Observability & evaluation | Request and safety logs, reminders, benchmarks | `src/chat/`, `src/notifications/`, `eval/` |

The algorithms A01–A23 are described one by one in [algorithms/](algorithms/Algorithms.md).

## Chat request sequence

```
UI  POST /chat {text, conversation_id?, page_context?}
 └► chat.service.send_message
     1. store user Message
     2. pipeline.route_request
          a. injection scan (safeguards.injection) ── flagged ──► decline + SafetyEvent
          b. rules.classify_by_rules (cheating, vague, exam, quiz, planner, retrieval, explain)
          c. no rule → LLM generate_json(RouteDecision); confidence < 0.6 → clarify
          d. LLM down → question-like → fallback, else clarify
          e. clarify twice in a row → fallback (max one clarifying question, CHT-04)
     3. HANDLERS[route](ctx)  → Response(text, sources, action?, quick_replies, checks_passed)
          retrieval/explain/fallback: search → passages in <source> tags → LLM → cite
                                       no hits → general answer labelled "not from your files"
                                       LLM down → show passages (extractive fallback)
          planner/exam/quiz: return an action card; nothing is saved until the user confirms
          decline/clarify: fixed bilingual texts (orchestrator/messages.py)
     4. store assistant Message + RequestLog(route, decided_by, confidence, checks, llm_calls, latency)
```

## Failure handling (R7)

| Failure | Behaviour |
|---|---|
| Invalid input | 422 `VALIDATION_ERROR` with field list; UI shows it next to the field |
| AI timeout / quota / network | `LLMError("LLM_UNAVAILABLE")` → handler fallback (extractive answer, rules-only routing); never a 500 |
| AI returns malformed JSON | validated by Pydantic → 1 retry → `LLM_BAD_OUTPUT` → fallback |
| AI answer without sources when sources existed | `checks_passed` lacks "grounded"; UI hides "from your files" badge |
| Injection text in a file | chunk `flagged`, still searchable, passages wrapped as data, warning in UI, SafetyEvent |
| Generated question fails a check | regenerate once, then drop (EXM-03) |
| Plan cannot fit | shortfalls returned, never silently dropped (SCH-05) |
| File parse fails / no text | `status=failed`, `error` set, Retry button (LIB-02) |

## Retrieval

1. **Parse** (LIB-02, M3): PDF → one text per page (`pypdf`); PPTX → one per slide; DOCX → split
   every ~3000 characters as "pages"; TXT/MD → page 1..n every ~3000 characters.
2. **Chunk**: per page, windows of `CHUNK_CHARS=800` characters with `CHUNK_OVERLAP=100`, cut at
   the nearest sentence end or whitespace; the next chunk's overlap starts at the beginning of a
   word, never inside one. Each chunk stores file_id, page, chunk_index, text,
   flagged. Metadata course/upload date come from the file row.
3. **Index**: `retrieval.search.index_chunks` adds chunks to FTS5 (`unicode61 remove_diacritics 2`,
   so "đệ quy" matches "de quy"). Embeddings (Gemini `GEMINI_EMBED_MODEL`) stored in
   `chunks.embedding` when the provider supports it.
4. **Search** (current): FTS5 BM25 for ordering; `score` = keyword coverage (share of the query's
   content words present in the chunk, 0..1). `RETRIEVAL_MIN_SCORE=0.25` decides "nothing relevant".
5. **Search** (M3 next, LIB-06 "meaning-based"): hybrid = `0.5 * coverage + 0.5 * cosine(query
   embedding, chunk embedding)` over the top 30 FTS candidates plus top 30 by cosine. Keep the
   keyword-only path as the fallback when embeddings are missing. Measure before/after with a
   retrieval benchmark (eval/cases/retrieval.jsonl: query → expected file + page).
6. **Provenance**: every answer carries `Source(file_id, file_name, page, chunk_id, score, snippet)`,
   one per file page (several passages from one page show one chip). Every file belongs to one
   student; the shared library (LIB-11) was dropped (ADR 0015).

## Diagrams

Editable draw.io sources in [diagrams/](diagrams/) (open the `.drawio` file, or the `.png`, which
embeds the diagram, at app.diagrams.net or in draw.io desktop):

- [overall-workflow](diagrams/overall-workflow.png): frontend → API → services → storage, AI + safety layer.
- [ai-dataflow](diagrams/ai-dataflow.png): chat pipeline (rules → LLM router → tool registry → tools →
  verify → respond) and the other AI entry points, all through `src/ai/llm.py`.
- [algorithm-dataflow](diagrams/algorithm-dataflow.png): the deterministic paths (planner steps 1–6,
  risk, grading, question checks, search scoring, rule routing, progress, notifications).

Update the diagram in the same PR when a flow it shows changes.

## Running

StudyMate runs on one computer: `python run.py` starts the backend and the web page.
