# Ideas backlog

Ideas for StudyMate that someone has proposed but that are **not part of the spec yet**. The spec is
[use-cases.md](use-cases.md) + [architecture.md](architecture.md) + [api.md](api.md). An idea only
becomes real when it is approved and built through the normal workflow in [engineering-rules.md](engineering-rules.md).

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
4. **Building an idea still follows the engineering rules:** a branch per use case, a separate `schema:` PR for
   any change to `schemas.py`, an ADR for design decisions, tests, docs/api.md, and a LOGBOOK.md row.
   An idea never overrides the engineering rules, use-cases.md or schemas.py.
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
| [IDEA-001](#idea-001-ai-teacher-tools-context-general-questions-and-web-resources) | AI teacher: tools, context, general questions and web resources | Khôi (lead) | 2026-11-08 | In progress (Phase 1 of 7 merged in PR #5; Phases 2–7 not started) | Khôi (lead) |
| [IDEA-002](#idea-002-practice-to-verify-then-a-real-exam-and-seven-more-exam-features) | Practice to verify, then a real exam, and seven more exam features | Khoa (M4) | 2026-11-14 | Done (merged in [PR #9](https://github.com/minhkhoidino-maker/StudyMate/pull/9), 2026-11-17) | Khoa (M4) |
| [IDEA-003](#idea-003-exam-feedback-round-essays-rule-first-grading-and-the-penguin-shop) | Exam feedback round: essays, rule-first grading and the penguin shop | Khôi (lead), Khoa (M4) | 2026-11-15 | Done (merged in [PR #9](https://github.com/minhkhoidino-maker/StudyMate/pull/9), 2026-11-17) | Khoa (M4) |
| [IDEA-004](#idea-004-the-chat-ai-as-teacher-and-supporter) | The chat AI as teacher and supporter | Khoa (M4) | 2026-11-20 | In progress (built, waiting for review) | Khoa (M4) |
| [IDEA-005](#idea-005-the-students-own-ai-key) | The student's own AI key | Team meeting (lead), written by Khoa (M4) | 2026-11-23 | In progress (built, waiting for review) | Khoa (M4) |
| [IDEA-006](#idea-006-canh-cut-everywhere-livelier-pages-and-a-bigger-shop) | Cánh Cụt everywhere, livelier pages and a bigger shop | Team meeting (lead), written by Khoa (M4) | 2026-11-23 | In progress (Phase 1 built, waiting for review; Phases 2–5 after the demo; Agent 2 takes over Phases 2–3 with Khoa) | Khoa (M4) |
| [IDEA-007](#idea-007-teaching-protocols-for-the-apps-ai) | Teaching protocols for the app's AI | Khôi (lead) | 2026-11-27 | Done (merged in [PRs #56–#58 and #60](https://github.com/minhkhoidino-maker/StudyMate/pulls) and [#83–#88](https://github.com/minhkhoidino-maker/StudyMate/pulls), 2026-11-28) | Khôi (lead) |
| [IDEA-008](#idea-008-penguin-aquarium-redesign) | Penguin-aquarium redesign | Khôi (lead) | 2026-11-27 | Done (merged in [PRs #79–#82](https://github.com/minhkhoidino-maker/StudyMate/pulls), 2026-11-28) | Khôi (lead) |
| [IDEA-009](#idea-009-drag-to-ask-chat-from-anywhere) | Drag-to-ask: chat from anywhere | Hà (M5) | 2026-11-27 | Proposed (postponed by the lead) | – |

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
| Status | **In progress: Phase 1 (docs) merged in PR #5 on 2026-11-08; Phases 2–7 not started, no code or schema changed yet, the chat still behaves the old way (checked 2026-11-20)** **Update 2026-11-21: Phase 3 (general questions) built by Khoa on the local branch `m2/cht-05-general-questions`, waiting for review (ADR 0006, schema v1.7).** **Update 2026-11-23: Phase 5 web search built by Khoa on `m2/cht-16-web-search`, waiting for review (ADR 0011, schema v1.10).** |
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

Each phase is its own branch and PR (the engineering rules).

- [x] **Phase 1: ADR and CHT-05 wording.** New CHT-05 text in `docs/use-cases.md` and
  [ADR 0006](decisions/0006-general-questions-carve-out.md). Branch `lead/cht-05-general-carve-out`,
  merged in PR #5 on 2026-11-08. Blocks Phase 3.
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
| 2026-11-08 | Khôi (lead) | Phase 1 merged in PR #5 |
| 2026-11-20 | Khôi (lead) | Review: Phases 2–7 not started. In the browser the chat had no memory of the previous message and still declined "What holiday is today?" |
| 2026-11-23 | Khoa (M4) | Phase 5 (web part only) built on the local branch `m2/cht-16-web-search`, stacked on `m2/schema-web-search` (schema v1.10): route `web`, Tavily search, topic-only queries, results scanned and wrapped as data, answers labelled and cited [W1]; [ADR 0011](decisions/0011-web-search.md). Not built: `fetch_page`, OCR in chat, Phase 6. Waiting for the lead's review |

---

## IDEA-002: Practice to verify, then a real exam, and seven more exam features

| Field | Value |
|---|---|
| Proposed by | Khoa (M4), with Claude Code |
| Date | 2026-11-14 |
| Status | **Done: merged to `main` in [PR #9](https://github.com/minhkhoidino-maker/StudyMate/pull/9) on 2026-11-17 (commits `8da9891` schema, `48f152f` progress, `c0fee87` exams, `fc260d5` frontend, `2f71545` docs). Schema v1.5 is still marked "Not reviewed yet" in schema-changelog.md** |
| Owner | Khoa (M4, exams; the role was written as M2 until the lead confirmed it on 2026-11-20) |
| Branch | `m2/exm-16-practice-verify` (merged in PR #9) |
| Checked against | commit `32904ce` |
| Affects | Exams EXM-03..12, new EXM-16..23, PRG-02, new PRG-05, CHT-06 quiz card, schemas v1.5 |

### Problem

- The review page showed every answer before the student took the exam, so the first attempt measured
  nothing. Hiding the answers leaves nobody to catch a wrong answer written by the AI.
- Editing or deleting a question changed the results of attempts that were already submitted, because
  results were rebuilt from the live questions.
- Exam cards showed `settings.num_questions`, not the real number of questions.
- Results said how many answers were wrong, not which ideas the student misunderstands.

### Goal

One loop: **practice verifies the questions, the real exam uses only verified ones.**

1. A new exam is a draft: the student sees the question texts, never the answers.
2. **Practice** gives feedback after each question (right or wrong, explanation, source sentence). A
   question the student has seen and did not report counts as verified.
3. A question that looks wrong is **reported**. The student fixes the answer, asks the AI to re-check it
   against the source passage, or drops the question. Code checks every new answer against the passage.
4. The **real exam** asks only verified questions, reworded so the student cannot answer from memory.
5. Results feed a weak-topic exam, a readiness score per course and the topic grid.

### Decisions already made

| Date | Decision | By |
|---|---|---|
| 2026-11-14 | The lead told Khoa he is free to redesign the exam module (reported by Khoa) | Khôi (lead), per Khoa |
| 2026-11-14 | Draft and unverified questions never show their answer or explanation, and cannot be edited until the student has practised them | Khoa |
| 2026-11-14 | The real exam rewords verified questions instead of generating new ones: one AI call per 10 questions, the reworded text is stored and reused, and it must pass deterministic checks or the original text is used | Khoa |
| 2026-11-14 | A reported question is fixed by the student or by the AI (button); the AI only proposes, the student applies | Khoa |
| 2026-11-14 | Each attempt stores a copy of its questions, so later edits never change old results (chosen over blocking edits) | Khoa |

### Plan

Written as one working tree first, to be split into commits: one `schema:` commit, then one per use case.

- [x] **Schema v1.5** (`schema:` PR): `AttemptMode`, `QuestionStatus`, `ReportReason`, `ResolveAction`,
  `Question.status / report_reason / original_answer / variants`, `Answer.sure / reported`,
  `Attempt.mode / questions` + `AttemptPublic`, `Exam.question_count / verified_count`, and the I/O models
  listed in [schema-changelog.md](schema-changelog.md).
- [x] **EXM-16 Practice mode**: `POST /attempts/{id}/check`, attempt snapshots, hidden answers.
- [x] **EXM-17 Report and fix**: report, AI re-check, resolve (keep / fix / reject).
- [x] **EXM-18 Real exam**: verified questions only, reworded, shuffled, timed.
- [x] **EXM-19 Sure or guess**: a mark per answer and a 2x2 result ("sure but wrong" = misconception).
- [x] **EXM-20 Weak-topic exam**: one button builds an exam from the topics the student gets wrong.
- [x] **EXM-21 Source sentence**: the source chip opens the file at the sentence that holds the answer.
- [x] **EXM-22 Ask why**: a panel under the answer explains why, written once by the AI from the source.
- [x] **EXM-23 Stop at 3 wrong answers** (a Practice switch; first "Three lives", then "Challenge"): answer until three wrong answers; best streak and personal record.
- [x] **PRG-05 Readiness**: a percentage per course on the Dashboard.
- [x] Bug fixes found in the review: the lost answer on submit (done in `m2/exm-06-fix-submit-autosave`),
  AI failure half-way through generation throwing away good questions, one shared topic for every
  fallback question, timed attempts that were never closed.

All items were merged together in PR #9; the schema change was its own commit, not a separate
`schema:` PR. The 2026-11-20 browser check (Gemini quota used up, so the offline fallback wrote the
questions) still gave all five questions from one file the same topic, "base case".

### Open questions

- Is "seen in practice and not reported" strong enough to call a question verified, or should the
  student press a confirm button per question? (Built: no extra click.)
- Should a real exam need a minimum number of verified questions? (Built: at least one.)
- Flashcards (EXM-14) still live in the browser's local storage; moving them to the server is not part
  of this idea.

### Execution log

| Date | Who | What happened |
|---|---|---|
| 2026-11-14 | Khoa (M4) | Idea written down after reviewing the exam module with Claude Code |
| 2026-11-14 | Khoa (M4) | Schema v1.5, backend and backend tests written on the local branch |
| 2026-11-14 | Khoa (M4) | Frontend written (exam list, review, take page with three modes, results, report dialog, Dashboard readiness, chat quiz on the new check endpoint) and tried in the browser with the offline stub AI. Rewording and the AI re-check were exercised only through test fixtures, not with Gemini. Not committed, not pushed, not reviewed |
| 2026-11-15 | Khoa (M4) | After trying the app: A–D labels, Full test type card, meaningful Vietnamese fill-in blanks, inline "Why?" panel (EXM-22, AI text stored), exit buttons, "Copy to edit", course picker on upload and in the exam form, medium difficulty, Challenge folded into Practice as "Stop after 3 wrong answers"; the Duplicate button removed from the exam list (attempts keep their own copy now; `POST /exams/{id}/duplicate` and LIB-10 stay) |
| 2026-11-16 | Khoa (M4) | Committed in five commits on `m2/exm-16-practice-verify`, merged `main` into it, opened PR #9 |
| 2026-11-17 | Khôi (lead) | Merged PR #9 into `main`. Status set to Done on 2026-11-20 |

## IDEA-003: Exam feedback round: essays, rule-first grading and the penguin shop

| Field | Value |
|---|---|
| Proposed by | Khôi (lead), feedback on the IDEA-002 report; built by Khoa (M4) with Claude Code |
| Date | 2026-11-15 |
| Status | **Done: merged to `main` with IDEA-002 in [PR #9](https://github.com/minhkhoidino-maker/StudyMate/pull/9) on 2026-11-17. Still open: schema v1.6 marked "Not reviewed yet" in schema-changelog.md, and the token change (row 5 below) waits for the lead's review** |
| Owner | Khoa (M4; written as M2 until the lead confirmed the role on 2026-11-20) |
| Branch | `m2/exm-16-practice-verify` (merged in PR #9, same branch as IDEA-002) |
| Checked against | commit `32904ce` |
| Affects | EXM-09, EXM-17, EXM-21, new EXM-24, EXM-25, new PRG-06..08, schemas v1.6, design tokens |

### Feedback from the lead and what was built

| # | Feedback | Built |
|---|---|---|
| 1 | Reporting a wrong answer should move to the chat, where the student argues and settles it | Report → Chat opens with the question, both answers and the source file; a panel above the conversation saves the decision. The student decides, because the AI can be wrong (EXM-17) |
| 2 | The full source name is cluttered | One file icon; name and page on hover (EXM-21) |
| 3 | Essays, graded on how the answer is presented | `essay` type with a rubric, photo of handwritten work (EXM-24, EXM-25) |
| 4 | A rules file for exam quality and how answers are explained | `src/ai/prompts/exam_protocol.md`, appended by code to every exam prompt |
| 5 | The UI looks like office software | Warmer ground, rounder corners, "key" buttons that press down, fun colours for coins, streaks and rewards, the penguin mascot. **Token change: needs the lead's review** (the engineering rules) |
| 6 | A streak of right answers, coins, a shop with boosts, a penguin mascot with outfits and holiday items | PRG-06, PRG-07, PRG-08 |
| 7 | Grade with an algorithm so the app depends less on the AI | Rules first for short answers and essays' cross-check (EXM-09) |

### Decisions

- The student settles a disputed answer, not the AI: the AI's re-check is a proposal only.
- Coins are paid once, when an attempt is submitted, from the counted answers; reported questions do
  not count. Fewer than 3 answers pay nothing, so starting and stopping attempts earns nothing.
- Seasonal windows repeat every year and live in `src/progress/rewards.py` with the prices, so they
  can be tuned before the demo without a schema change.
- The penguin is drawn in code (SVG) from tokens: no image files, works in light and dark mode.

### Log

| Date | Who | What |
|---|---|---|
| 2026-11-15 | Khoa (M4) | Written and tested locally (263 backend tests pass with the stub AI; browser check of shop, 50/50, essay, report → chat, result reward, light/dark, 375 px) |
| 2026-11-17 | Khôi (lead) | Merged with IDEA-002 in PR #9. Status set to Done on 2026-11-20 |
| 2026-11-20 | Khôi (lead) | Review: on a 360 px phone the penguin and the Ask StudyMate button cover the dashboard's Quick add button |

## IDEA-004: The chat AI as teacher and supporter

| Field | Value |
|---|---|
| Proposed by | Khoa (M4), who took over chat from the lead on 2026-11-20 |
| Date | 2026-11-20 |
| Status | **In progress: built and tried with real AI on `m2/cht-14-teacher-supporter`, waiting for the lead's review; not pushed** |
| Owner | Khoa (M4) |
| Branch | `m2/cht-14-teacher-supporter` (stacked on `m2/cht-10-chat-protocol`) |
| Checked against | commit `f3984da` |
| Affects | CHT-01, CHT-05, CHT-14, orchestrator, safeguards, prompts |

### Problem

The chat explained topics but ignored how the student felt. "Mình nản quá, chán học rồi" got a
clarify chip or a decline, and a stressed student asking a question got the same flat answer as
anyone else. A study companion should also help a student keep going.

### What was built

- `src/safeguards/wellbeing.py`: keyword rules (vi + en) return `crisis`, `stressed` or none.
  No AI, nothing stored, not a diagnosis.
- Crisis words are handled **before** every other rule with fixed text: talk to someone you trust
  or the university's counselling service; in danger, call 115. No LLM call, no SafetyEvent.
- A stressed message with no study request goes to the **supporter** (`support_stressed` card): one natural
  sentence about what is hard, one 25-minute next step built from the student's own most urgent
  deadline (titles and dates only), and an offer (break, plan the week, explain again), plus
  quick replies. Fixed fallback text when the AI is down.
- A stressed study question stays with the **teacher**, told "Student mood: stressed"; section 5
  of `chat_protocol.md` makes it start with one supportive line and end with a small next step.
- Teacher rules for everyone (section 5): explain then check, hints first for exercises, praise
  what was right before correcting.
- **The chat follows the conversation** (2026-11-21): the last 4 messages go to the router and
  the answer as data (`src/orchestrator/memory.py`; 6 in guided mode; none in private chats). A
  short or code-only message keeps the chat's language. Asking again about a topic just explained
  gets another angle: code tells the model, and an answer sharing more than half of its words
  with the last one is rewritten once (`no_repeat`).
- **Longer memory** (2026-11-23): up to 12 messages (16 in guided mode), each cut to 800
  characters (1500 guided), and the whole block kept within 4000 characters (9000 guided), newest
  first, so a long chat stays under the free tokens-per-minute limits. The router still sees only
  the last 4. Asked for in the team meeting of 2026-11-21 ("4 messages is too short to teach step
  by step").
- **More moods** (2026-11-21): "buồn" (not "buồn ngủ"), "sad", "down"; a stressed message that
  names a hard topic ("c++ pointer khó hiểu quá nên mình nản") goes to the teacher, told the mood,
  instead of only being comforted.

### Execution log

| Date | Who | What |
|---|---|---|
| 2026-11-21 | Khoa (M4) with Claude Code | Conversation memory and moods after Khoa's test chat (answers did not follow each other, "c++ pointer" got English, "hơi buồn" got a cliché, "pointer khó hiểu… nản" got only comfort). New `eval/run_followup.py` built from that chat: 6/8 without memory, 8/8 with memory, 9/9 with the repeat case; in the browser the same chat went from 70–74 % repeated words between answers to 45 %. Not reviewed by the lead yet |
| 2026-11-21 | Khoa (M4) with Claude Code | Supporter fix after Khoa's test ("bị điểm kém" got "Mình thấy thật nản" and an unrelated deadline task): code now names the situation (bad grade / workload / unclear, `wellbeing.detect_situation`) and passes weak topics; `support.md` rewritten (friendly senior voice, the student is always "bạn"). `eval/run_support.py` 4/8 → 8/8 |
| 2026-11-20 | Khoa (M4) with Claude Code | Built on `m2/cht-14-teacher-supporter`; routing eval 48/48, red-team 100 % caught / 0 % false positives, chat quality 12/12 (real AI, groq+gemini) |

---

## IDEA-005: The student's own AI key

| Field | Value |
|---|---|
| Proposed by | Team meeting of 2026-11-21 (the lead asked for it; Khoa and Hà to build it), written by Khoa (M4) with Claude Code |
| Date | 2026-11-23 |
| Status | **In progress: built on local branches, waiting for review** |
| Owner | Khoa (M4) |
| Branch | `m2/schema-user-ai-key` (schema v1.11), then `m2/set-06-user-ai-key` |
| Checked against | commit `48229f3` |
| Affects | settings, ai, chat; CHT-01, SET-05 |

### Problem
The team's free AI keys run out during demos and tests (Groq: 8000 tokens a minute; the free
OpenRouter list lasted 37 minutes in the lead's test). Smarter paid models are not affordable for
the whole team, but a student who already has a key (ChatGPT, Claude, Gemini, OpenRouter...) could
use it.

### Goal
In Settings a student pastes their own key, StudyMate checks it, picks the strongest model the key
can use (or the one the student chooses), and the chat tries that key first, falling back to the
team's providers when it fails. A small benchmark compares models on the chat-quality cases, so the
team can see which model is smarter.

### Decisions already made
| Date | Decision | By |
|---|---|---|
| 2026-11-21 | Users may enter their own key; a ranking table by model name puts the smarter models first; a test table compares them | Team meeting (lead) |
| 2026-11-23 | Only OpenAI-compatible endpoints (one client); key encrypted with Fernet; chat only for now ([ADR 0012](decisions/0012-user-ai-key.md)) | Khoa (M4) |

### Plan
- [ ] Phase 1: schema v1.11 (`AiKey*`, table `user_ai_keys`), separate PR for the lead
- [ ] Phase 2: `/settings/ai-key` endpoints, model ranking, key encryption, chat uses the key first, Settings tab "AI"
- [ ] Phase 3: `eval/run_models.py` benchmark table; later, exams and other AI features may use the key too

### Open questions
- Should exams and file summaries also use the student's key? (Now: chat only.)
- Default to the strongest model may cost the student money: is a "cheapest good model" option needed?

### Execution log
| Date | Who | What happened |
|---|---|---|
| 2026-11-23 | Khoa (M4) with Claude Code | Idea written down; Phase 1 (schema v1.11) built on `m2/schema-user-ai-key` |
| 2026-11-23 | Khoa (M4) with Claude Code | Phases 2 and 3 built on `m2/set-06-user-ai-key`: endpoints, ranking, encryption, chat uses the key first, Settings tab "AI", `eval/run_models.py`. Benchmark on the team's keys: gemini-3.5-flash-lite 12/12; gpt-oss-120b 5/5 answered (7 hit Groq's per-minute limit); gemini-3.5-flash 0 answered (quota, timeouts). Waiting for review |

---

## IDEA-006: Cánh Cụt everywhere, livelier pages and a bigger shop

| Field | Value |
|---|---|
| Proposed by | Team meeting of 2026-11-21 (the lead: "like Duolingo, the mascot must appear everywhere and do something"; a shop with many items like Wayground), written by Khoa (M4) with Claude Code |
| Date | 2026-11-23 |
| Status | **In progress: Phase 1 built on `m2/prg-08-mascot-everywhere`, waiting for review. Phases 2–5 planned for after the demo** |
| Owner | Khoa (M4) (Progress / PRG-08 owns the mascot and the shop) |
| Branch | `m2/prg-08-mascot-everywhere` (Phase 1) |
| Update 2026-11-27 | Agent 2 (IDEA-008, the lead's sub-agent) takes over Phases 2–3 with Khoa, decided by Khôi (lead) |
| Checked against | commit `5bc3cd6` |
| Affects | frontend (all pages), progress (shop, rewards); PRG-06..08 |

### Problem
Cánh Cụt (PRG-08) shows up only on the Dashboard, in the chat and in the shop, and does little
there; the pages feel "office-like". The shop has 3 boosts and about 8 skins
(`src/progress/rewards.py`), so there is little to save coins for.

### Goal
The penguin is part of every page and reacts to what the student does, the app moves a little
(without slowing anyone down), and the shop gives reasons to keep studying. Study comes first:
nothing here may hide content, block a click or play sound by default.

### Decisions already made
| Date | Decision | By |
|---|---|---|
| 2026-11-23 | CSS keyframes on the existing SVG penguin first (no new animation library; Motion is already in the stack for page-level moves). Every animation stops under `prefers-reduced-motion`; durations follow docs/frontend-design.md | Khoa (M4) |
| 2026-11-23 | Mascot props describe what it does (`holding`, `pose`, `mood`), so each page adds one prop instead of a new drawing | Khoa (M4) |

### Plan
- [ ] **Phase 1 (before the demo): one action.** `Mascot holding="telescope"`: while the chat
  waits for the AI, the penguin looks through a telescope that sweeps slowly. Built.
- [ ] **Phase 2: one action per page** (after the demo, about 1 week). Schedule: holds a clock and
  points at the "now" line; Library: reads a book while a file is processed; Exams: holds a
  pencil while grading, cheers or comforts on the result (moods already exist); Progress: waters a
  plant that grows with the weekly streak; empty states: a penguin with a hint instead of plain
  text. Each is one prop + one keyframe, checked at 360 px, light and dark.
- [ ] **Phase 3: livelier pages.** Page enter (fade + 8 px slide, 180 ms), list items appearing
  in a short stagger, a small burst when a task or session is marked done. Only `transform` and
  `opacity`; nothing on typing or keyboard-repeated actions (emil-design-eng rules).
- [ ] **Phase 4: a bigger shop** (Wayground-style variety; needs a `schema:` PR for item kinds):
  backgrounds and chat themes, avatar frames, penguin poses and emotes, more power-ups for
  practice (extra time, hint, skip one question), and seasonal sets (Tết, Halloween, exam season).
  Prices balanced against `BASE_COINS` and streak bonuses so a week of study buys one item.
- [ ] **Phase 5: evaluation.** Ask 5 classmates before/after which pages feel livelier and
  whether anything gets in the way; check page load time does not grow by more than 10 %.

### Open questions
- Who draws new skins and poses (same flat SVG style)? Team members, or generated and redrawn?
- Should coins buy anything that affects grades in practice (power-ups), or only looks?
- Sound effects: off by default; worth adding at all?

### Execution log
| Date | Who | What happened |
|---|---|---|
| 2026-11-23 | Khoa (M4) with Claude Code | Idea written down; Phase 1 (telescope while the chat thinks) built on `m2/prg-08-mascot-everywhere` |
| 2026-11-27 | Khôi (lead) | Agent 2 (IDEA-008) takes over Phases 2–3 with Khoa. Phase 3's page enter changes to fade + 6 px, 200 ms, stagger 40 ms, at most 6 items (rule R10, [ADR 0017](decisions/0017-penguin-aquarium-theme.md)); Khoa to agree |

---

## IDEA-007: Teaching protocols for the app's AI

| Field | Value |
|---|---|
| Proposed by | Khôi (lead), researched by Agent 1 (a Claude Code sub-agent of the lead's session) |
| Date | 2026-11-27 |
| Status | **Done: all phases merged. PRs [#56](https://github.com/minhkhoidino-maker/StudyMate/pull/56), [#57](https://github.com/minhkhoidino-maker/StudyMate/pull/57), [#58](https://github.com/minhkhoidino-maker/StudyMate/pull/58), [#60](https://github.com/minhkhoidino-maker/StudyMate/pull/60), [#83](https://github.com/minhkhoidino-maker/StudyMate/pull/83)–[#88](https://github.com/minhkhoidino-maker/StudyMate/pull/88), merged 2026-11-28** |
| Owner | Khôi (lead) |
| Branch | `worktree-agent-ac3b6d21a1ccbbe1e` (Phase 1, docs in the design notes) |
| Checked against | commit `9e5fca1` |
| Affects | chat, orchestrator, safeguards, ai prompts, library, exams, planner (read only), eval; CHT-01, CHT-05, CHT-14, EXM-24, new ACC-12, CHT-17, CHT-18, LIB-14, LIB-15 |

### Problem
The chat teaches with a few long prompts written for university students. Free models follow
long prompts badly, the answer style is the same whether the deadline is in a week or in two
hours, and younger students get university wording.

### Goal
Short teaching protocols ("cards"), one per situation, picked and checked by code, with level
blocks for primary, middle, high school and university, so the AI teaches like a tutor: learn a
file unit by unit, cram before a near deadline, solve a problem with hints, support a stressed
student, grade essays fairly, and ask before scheduling.

### Decisions already made
| Date | Decision | By |
|---|---|---|
| 2026-11-27 | Audience is every student; small class project, no legal review; web search on for all levels; level inferred by the AI, saved on the account, correctable by a chip ([ADR 0018](decisions/0018-teaching-protocols.md)) | Khôi (lead) |
| 2026-11-27 | Cards are small Markdown files in `src/ai/prompts/`, picked by code, checked by code, one rewrite, then a fallback; urgency computed by code (the AI may help estimate effort) | Khôi (lead) |
| 2026-11-27 | The full lesson plan is shown as a navigable unit tree with time estimates in a "lesson" tab of the Ask StudyMate panel (CHT-17) | Khôi (lead) |
| 2026-11-27 | When it is unclear whether work is graded, the AI asks whether the student needs the answer or wants to learn (CHT-18); graded work is never solved in full | Khôi (lead) |
| 2026-11-27 | Code-file uploads and diagram reading are added (LIB-14, LIB-15); crisis texts stay code-only | Khôi (lead) |
| 2026-11-27 | Hard steps go to Claude Sonnet, cheap steps to the free providers ([ADR 0016](decisions/0016-model-tiers.md)) | Khôi (lead) |

### Plan
Each phase is its own branch and PR (the engineering rules), in Agent 1's suggested order.
- [x] Phase 1: research, 35 situations, framework and 14 draft cards (the design notes)
- [ ] Phase 2: `schema:` PR by the lead: learner level, urgency, lesson state, the cards' JSON
  outputs, message parts
- [ ] Phase 3: framework code (card rendering, urgency, card selection, checks) with stub tests
- [ ] Phase 4: low-risk swaps first: essay grading, the stressed student, general questions, each
  with eval before and after
- [ ] Phase 5: scheduling interview and revisit offers
- [ ] Phase 6: learn a file and cram review, with the lesson tab (CHT-17) and Agent 2's UI parts
- [ ] Phase 7: guided solving, after code-file uploads and diagram reading (LIB-14, LIB-15)
- [ ] Phase 8: exam supervision (a second AI pass over generated questions)
- [ ] Phase 9: model tiers (ADR 0016), after the free-model branch

### Open questions
The rest of the 17 questions in Agent 1's README: unit-quiz answers and mastery (PRG-02, PRG-05),
flagged chunks in quizzes, the urgency constants, the hard-tier budget, the revisit card (option A
or B, IDEA-001's question), the essay `evidence` field, the supervisor's cost, a helpline number
from an official source.

### Execution log
| Date | Who | What happened |
|---|---|---|
| 2026-11-27 | Khôi (lead) with Claude Code (Agent 1) | Idea written down. Phase 1 on `worktree-agent-ac3b6d21a1ccbbe1e`: references, inventory, situations, framework, 14 cards, tool contracts, message parts. Docs only |
| 2026-11-27 | Khôi (lead) | Decisions above recorded in ADRs 0016 and 0018 on `lead/docs-three-agent-project` |
| 2026-11-28 | Khôi (lead) with Claude Code | Merged: #56 docs and decisions; #57 schema v1.17 (ACC-12, CHT-17, CHT-18, LIB-14, LIB-15); #58 schema v1.18 (chunk ids, scene switch); #60 protocol framework; #83 Phase 2 core (teaching protocols, lesson tab, code files, hardening); #84 and #88 lesson tab UI; #85 cards replace the old prompts (Phase 4); #86 LIB-03 AI file scan; #87 eval runners and red-team set 3. The Plan boxes above were not ticked: the PR titles do not show each phase one by one. The lead confirms the phases before this status is final |

---

## IDEA-008: Penguin-aquarium redesign

| Field | Value |
|---|---|
| Proposed by | Khôi (lead), designed by Agent 2 (a Claude Code sub-agent of the lead's session) with the `ui-ux-pro-max` and `emil-design-eng` skills |
| Date | 2026-11-27 |
| Status | **Done: merged in [PRs #79–#82](https://github.com/minhkhoidino-maker/StudyMate/pulls) on 2026-11-28 (tokens, rules R1–R10 and motion fixes F1–F13; schedule contrast; penguin poses and scenes; SET-07 scene setting on the account)** |
| Owner | Khôi (lead) |
| Branch | `worktree-agent-a64accf895a0829f8` (Phase 1, docs in the design notes); `lead/ui-aquarium-tokens` (Phase 2, in Agent 2's worktree, not merged) |
| Checked against | commit `9e5fca1` |
| Affects | frontend (all pages), docs/frontend-design.md, tokens; PRG-08, IDEA-006, new SET-07 |

### Problem
The "Bạc hà" palette uses teal for grounds, accent and icons, so the steps look alike and pages
have no scene. Cánh Cụt does little, and the motion rules disagree with the code in places.

### Goal
A cold, white-lit penguin exhibit with a pool-blue accent and a "night aquarium" dark theme; a
decorative scene band per page; one acting penguin per screen that never blocks a click; one
motion system; everything tested headless before a PR.

### Decisions already made
| Date | Decision | By |
|---|---|---|
| 2026-11-27 | ui-ux-pro-max is the design guide for the whole UI; every decision it leads to is written into docs/frontend-design.md ([ADR 0017](decisions/0017-penguin-aquarium-theme.md)) | Khôi (lead) |
| 2026-11-27 | Penguin-aquarium theme replaces "Bạc hà"; rule changes R1–R10 accepted | Khôi (lead) |
| 2026-11-27 | Aquarium scenes setting (lively / calm / off) stored on the account (SET-07) | Khôi (lead) |
| 2026-11-27 | Agent 2 takes over IDEA-006 Phases 2–3 with Khoa (R10) | Khôi (lead) |

### Plan
Agent 2's proposed order:
- [x] Phase 1: references, palette, assets and motion, penguin state machine, rule changes, test loop
- [ ] Phase 2: tokens and the docs/frontend-design.md sections (R1–R10)
- [ ] Phase 3: motion fixes F1–F13 from `assets-motion.md`
- [ ] Phase 4: tank-window band and the penguin state machine
- [ ] Phase 5: scenes page by page
- [ ] Phase 6: the chat parts from Agent 1 (message-parts.md) and the lesson tab (CHT-17)

### Open questions
From Agent 2's README: approval of the references, the band height on laptops, the chat tunnel
size, who draws the poses, and Playwright in `devDependencies`.

### Execution log
| Date | Who | What happened |
|---|---|---|
| 2026-11-27 | Khôi (lead) with Claude Code (Agent 2) | Idea written down. Phase 1 on `worktree-agent-a64accf895a0829f8`: 33 references, palette with a contrast table, 13 motion findings, the penguin state machine, R1–R10, test loop. Docs only; PR numbers fixed in a second commit |
| 2026-11-27 | Khôi (lead) | Decisions above recorded in ADR 0017 on `lead/docs-three-agent-project` |
| 2026-11-28 | Khôi (lead) with Claude Code | Merged: #79 tokens, rules R1–R10 and motion fixes F1–F13; #80 schedule past-day contrast; #81 penguin poses (toboggan, swim, dive), aquarium scenes and act frames; #82 SET-07 scene setting saved on the account. The Plan boxes above were not ticked: the PR titles do not show each phase one by one. The lead confirms the phases before this status is final |

---

## IDEA-009: Drag-to-ask: chat from anywhere

| Field | Value |
|---|---|
| Proposed by | Hà (M5), in PR #53 (`m5/account-security-drag-to-ask`) |
| Date | 2026-11-27 (written down; the PR was opened earlier) |
| Status | Proposed. **Postponed by the lead**: PR #53 was closed without merging on 2026-11-27. Nothing executed on `main` |
| Owner | – |
| Branch | – |
| Checked against | commit `9e5fca1` |
| Affects | frontend shell (Ask StudyMate button and panel), chat; global layout |

### Problem
To ask about something on a page, the student opens the Ask StudyMate panel and types or pastes
the context by hand.

### Goal
Later, the student can start a chat from anywhere in the app, for example by dragging something
onto the Ask button, so the question carries its context.

### Decisions already made
| Date | Decision | By |
|---|---|---|
| 2026-11-27 | Postponed: done later, so the user can chat from anywhere. PR #53 closed, not merged | Khôi (lead) |

### Plan
- [ ] Phase 1: re-check the closed PR #53 against the new shell (ADR 0017) and split it into one
  branch per use case

### Open questions
- Agent 2's question 10: should the drag line become the penguin's fishing line?

### Execution log
| Date | Who | What happened |
|---|---|---|
| 2026-11-27 | Khôi (lead) | Idea written down from closed PR #53 (Hà, M5). Postponed. Nothing executed |
