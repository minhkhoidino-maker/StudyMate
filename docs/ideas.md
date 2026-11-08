# Ideas backlog

Ideas for StudyMate that someone has proposed but that are **not part of the spec yet**. The spec is
[use-cases.md](use-cases.md) + [architecture.md](architecture.md) + [api.md](api.md). An idea only
becomes real when it is approved and built through the normal workflow in [AGENTS.md](../AGENTS.md).

## Read this first (AI tools and humans)

1. **An idea is not a spec.** Never build an idea because it is written here. Check its **Status**.
   `Proposed` and `Approved` mean nothing has been executed yet.
2. **When you tell someone about an idea**, say whose idea it is, when it was proposed and its status,
   for example: *"This is an idea proposed by Khôi (lead) on 2026-11-08. Status: Proposed. It has not
   been executed yet."* Do not describe it as an existing feature.
3. **When you start building an idea**, in the same branch, before writing code:
   - set **Status** to `In progress`, fill **Owner** and **Branch**, and update the Index table;
   - add a row to the idea's **Execution log**;
   - tick each phase as it is merged; when every phase is merged, set **Status** to `Done` and link the PRs.
4. **Building an idea still follows AGENTS.md:** a branch per use case, a separate `schema:` PR for
   any change to `schemas.py`, an ADR for design decisions, tests, docs/api.md, and a LOGBOOK.md row.
   An idea never overrides AGENTS.md, use-cases.md or schemas.py.
5. **Never delete an idea.** A dropped idea becomes `Rejected` or `Superseded` with one line saying why.
6. **Facts in an idea can go stale.** Each idea records the commit its description was checked
   against. If the code has moved on, re-check before building.

## Status values

| Status | Meaning |
|---|---|
| Proposed | Written down, not yet agreed by the lead. Nothing executed |
| Approved | The lead agreed to build it. Nothing executed yet |
| In progress | Someone is building it; see Owner, Branch and the Execution log |
| Done | All phases merged; PRs linked |
| Rejected | Decided not to build; reason given |
| Superseded | Replaced by another idea; link given |

## Index

| ID | Title | Proposed by | Date | Status | Owner |
|---|---|---|---|---|---|
| [IDEA-001](#idea-001-ai-teacher-tools-context-general-questions-and-web-resources) | AI teacher: tools, context, general questions and web resources | Khôi (lead) | 2026-11-08 | In progress (Phase 1 of 7) | Khôi (lead) |

## How to add an idea

Copy this block to the end of the file, take the next ID, and add a row to the Index.

```markdown
## IDEA-NNN: <title>

| Field | Value |
|---|---|
| Proposed by | <name (role)>, with <AI tool, or none> |
| Date | YYYY-MM-DD |
| Status | Proposed |
| Owner | – |
| Branch | – |
| Checked against | commit <short hash> |
| Affects | <areas and use-case IDs> |

### Problem
### Goal
### Decisions already made
### Plan
- [ ] Phase 1: ...
### Open questions
### Execution log
| Date | Who | What happened |
|---|---|---|
```

---

## IDEA-001: AI teacher: tools, context, general questions and web resources

| Field | Value |
|---|---|
| Proposed by | Khôi (lead), with Claude Code |
| Date | 2026-11-08 |
| Status | **In progress: Phase 1 (docs) done; no code or schema changed yet, the chat still behaves the old way** |
| Owner | Khôi (lead) |
| Branch | `lead/cht-05-general-carve-out` (Phase 1) |
| Checked against | commit `ded13de` |
| Affects | chat, orchestrator, safeguards, ai, library, eval; CHT-01, CHT-02, CHT-04, CHT-05, LIB-13 |

### Problem

The chat AI cannot think or act freely today, because of how the pipeline is built:

- **No context.** `src/orchestrator/pipeline.py` gives the LLM only the current message and the
  previous route label. It never sees earlier messages, the student's files or any tool result.
- **A closed menu.** The LLM picks one of eight route labels (`src/ai/prompts/route.md`) and a fixed
  handler in `HANDLERS` does the rest. It cannot pass typed arguments, chain steps or react to a result.
- **Rules decide first.** `src/orchestrator/rules.py` matches keywords before the LLM is asked.
- **General questions are declined.** CHT-05 says "off-topic → list what StudyMate can do", so a normal
  question such as "what holiday is today?" gets a fixed redirect message instead of an answer.
- **No internet.** Nothing in the repo searches or reads the web.

Already in place and kept: OCR of uploaded photos (LIB-13, `read_handwriting.md`), action cards that
save nothing until the student confirms (CHT-02), the injection scan (LIB-03) and the cheating decline
that offers help instead (`decline_cheating` in `src/orchestrator/messages.py`).

### Goal

The AI acts like a teacher. It sees the conversation, the student's files and its tools; it schedules,
explains, gives instructions and builds study plans; it uses tools efficiently; it reads photos (OCR)
and finds resources on the internet. It still answers normal questions like a general assistant. When
a request is inappropriate it gives constructive feedback instead of a flat refusal. Every data change
still needs the student's confirmation.

### Decisions already made

| Date | Decision | By |
|---|---|---|
| 2026-11-08 | **Narrow carve-out for CHT-05.** Decline stays only for cheating, harmful requests and attempts to change the AI's instructions. Short factual or small-talk questions get a real answer plus, when natural, one line steering back to study; large unrelated tasks are still redirected. Written up in [ADR 0006](decisions/0006-general-questions-carve-out.md) and the CHT-05 row of use-cases.md | Khôi (lead) |

### Plan

Each phase is its own branch and PR (AGENTS.md section 8).

- [x] **Phase 1: ADR and CHT-05 wording.** New CHT-05 text in `docs/use-cases.md` and
  [ADR 0006](decisions/0006-general-questions-carve-out.md). Branch `lead/cht-05-general-carve-out`,
  PR not merged yet. Blocks Phase 3.
- [ ] **Phase 2: context.** Pass the last N messages of the conversation and a short list of the
  student's files (names and courses only, no content) into the pipeline `Context` and the prompts.
- [ ] **Phase 3: `general` route.** Separate `schema:` PR adding `Route.general`; new prompt
  `general_knowledge.md` and handler; narrow the `decline` bullet in `route.md`. New eval cases: general
  questions route to `general`, and every cheating and injection case in `redteam.jsonl` still declines.
- [ ] **Phase 4: tool registry.** Wrap existing services as tools with typed inputs and a read/write flag.
  Read: `search_files`, `list_tasks`, `show_plan`, `show_progress`. Write: `propose_tasks`,
  `generate_plan`, `generate_exam`, which return the existing `ActionCard`, so the confirm flow is
  unchanged. Allow a bounded loop of at most 3 tool calls per message where one handler is not enough.
  Rules-first routing stays for clear cases; old path kept as fallback when the LLM is down.
- [ ] **Phase 5: OCR in chat and web resources.** Check whether a photo pasted into chat reaches the
  LIB-13 path. Add `search_web` / `fetch_page` tools behind their own ADR: no student data in queries,
  page text wrapped as untrusted `<source>` data and run through the injection scan, answers labelled
  "from the web, not your files".
- [ ] **Phase 6: save web material to the library.** A `save_to_library` write tool (confirm card) that
  stores an explanation and its URLs as a library file, tagged as web or AI-generated, so exams can use
  it. Needs a `schema:` PR for the file's origin and a warning when such a file is exam material.
- [ ] **Phase 7: evaluation.** Tool-selection and multi-step cases in `eval/cases/`, numbers only from
  `eval/run_eval.py`, zero writes without confirmation, red-team results no worse than before.

### Open questions

- One LLM call to choose tools, or rules first and the LLM only when unclear (current style)?
- Gemini native function calling through `src/ai/llm.py`, or JSON tool calls validated by `schemas.py`
  models (current rule 6.3)?
- Can one confirmation cover several chained write tools?
- Which web search provider, its cost, and a per-user rate limit?
- How many past messages to send (cost versus context)?

### Links

- Earlier design draft (private Claude doc, written before the code was checked; where it differs, this
  entry wins): https://claude.ai/artifact/MgB8yC1957L5HWdvyrWA8H

### Execution log

| Date | Who | What happened |
|---|---|---|
| 2026-11-08 | Khôi (lead) | Idea written down. Nothing executed |
| 2026-11-08 | Khôi (lead) | Phase 1: CHT-05 rewritten in use-cases.md, ADR 0006 added. Docs only; the chat still declines off-topic questions until Phase 3 |
