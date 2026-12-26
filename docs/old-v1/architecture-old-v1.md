# Architecture

StudyMate follows the course's reference pipeline:
**request → understand → route → retrieve/compute → reason → verify → respond/act.**
AI is one component. Routing rules, the planner, grading and every check are deterministic code.

## System context

```
 Student (browser, laptop or phone)
        │  HTTPS, cookie session
        ▼
 React app (frontend/)  ──/api/v1──►  FastAPI (src/)  ──►  SQLite file (data/studymate.db)
                                         │                  + FTS5 index + uploads on disk
                                         └──►  Gemini API (only retrieved passages, never whole files)
```

## Components (folder = component = owner)

| Layer (reference architecture) | Component | Folder | Owner |
|---|---|---|---|
| User / client | Web UI, Ask panel | `frontend/` | M5 (shell), each owner (pages) |
| Input understanding | Schemas + validation, language detection, injection scan | `src/models/`, `src/safeguards/` | L |
| Orchestration | Router (rules → LLM → defaults), handlers, clarify/fallback | `src/orchestrator/` | L |
| Capability: algorithms | Planner, grading of MC/TF/fill-in, risk colors | `src/planner/`, `src/exams/` | M2, M4 |
| Capability: retrieval | Parse, chunk, index, search | `src/library/`, `src/retrieval/` | M3 |
| Capability: AI | Answering, question writing, short-answer grading, free-text parsing | `src/ai/` + callers | L, M4 |
| Data & tools | SQLite, files on disk, Gemini | `src/db.py`, `data/` | L |
| Validation & safety | Output checks (grounded, 4 options, answer in source), decline policy | `src/safeguards/`, handlers | L, M4 |
| Observability & evaluation | RequestLog, SafetyEvent, Feedback, benchmark | `src/chat/`, `eval/` | M5, L |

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

- [overall-workflow](diagrams/overall-workflow-old-v1.png): frontend → API → services → storage, AI + safety layer.
- [ai-dataflow](diagrams/ai-dataflow-old-v1.png): chat pipeline (rules → LLM router → tool registry → tools →
  verify → respond) and the other AI entry points, all through `src/ai/llm.py`.
- [algorithm-dataflow](diagrams/algorithm-dataflow-old-v1.png): the deterministic paths (planner steps 1–6,
  risk, grading, question checks, search scoring, rule routing, progress, notifications).

Update the diagram in the same PR when a flow it shows changes.

## Deployment

MVP runs locally (two terminals: backend + frontend) for development and the final demo.
Deployment is optional and out of scope until week 9.
