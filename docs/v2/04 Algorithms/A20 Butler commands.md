---
tags: [algorithm, ai, Q2]
id: A20
status: approved
---
# A20 Butler commands (understand → plan → confirm → act → undo)

> [!abstract] In one sentence
> Turn a sentence typed to the butler into a concrete plan of actions, show the plan, read the user's own-words reply to see whether they agree, then run each action through the app's normal functions — live, stoppable and undoable.

Feature description: [[Chat module]].

## Decided by the lead
- Chat is a **global butler**, not a module; it helps with **schedule, settings, summaries, creating/editing content**, and still **answers study questions** ([[Chat module]]).
- It **describes its plan like Claude**, and the user **confirms with their own sentence** ([[Chat module]]).
- **Live edit**: the user sees the asset or schedule change as it happens; **Stop + undo** ([[Chat module]]).
- **Claude is the main AI** ([[AI usage (API key)]]).

> [!check] More decisions (2026-12-10)
> - The butler **uses the current page and selection** as context.
> - It may **suggest sometimes** (the user can turn suggestions off). Proposal: suggestions come from rules (e.g. missions left late in the day, a deadline at risk, a weak topic before an exam), not from the AI deciding to talk.
> - **Never in the action catalogue**: deleting Books/assets, changing the account or AI key.

> [!check] Decided (2026-12-10, round 2)
> - **No AI**: only rule-understood commands run; study questions return matching passages from the user's Books ([[A19 Chat context retrieval]]).
> - **Suggestion triggers** (rules): missions left late in the day; a deadline at risk; a weak topic before an exam; a scheduled Book not touched for days. Proposal for the numbers: after 20:00 with missions left; when the deadline check breaks rules or warns; within 3 days of an exam with a weak topic; 5 days without progress.
> - **Conversations**: the user picks an old chat or starts a new one before chatting.

> [!check] Decided (2026-12-10, round 3)
> - **Summaries**: algorithm first (facts chosen by [[A18 Progress aggregation]], key terms from [[A02 Organize and connect]]'s extractor), AI writes the text.
> - **Multi-step commands** become **one plan**, confirmed once (still split if longer than `MAX_ACTIONS_PER_PLAN`).
> - **Visible action history** of every butler action, with Undo where possible.
> - **Undo lasts until the chat ends** (replaces `UNDO_KEEP` below).

> [!check] Conflicts resolved (2026-12-10)
> - Undo may **remove what the butler created in that chat** (exception to "never delete").
> - In shared Books, Undo reverts **only the butler's own changes** (per-change version history), keeping other members' later edits.

> [!check] Decided (2026-12-10, answer sheet [[Answer sheet decisions]])
> - ~~**Offline intent classifier**~~ **dropped on 2026-12-11** ([[Decisions 2026-12-11]] D10: without AI the butler is off; with AI on, AI reads commands and confirmations). Old text: (fastText, or Naive Bayes if fastText is too heavy) sits **between the rules and AI**: rules first, then the classifier, AI only when both are unsure. Trained on the butler benchmark commands (VI + EN). In No-AI mode it lets the butler understand many more commands than the fixed patterns.
> - ~~**Offline summaries**~~ **dropped on 2026-12-11** (same reason). Old text: with a **submodular summarizer** (Lin & Bilmes 2011): picks sentences from the Book/asset that cover the most ideas without repeating — used when AI is off; with AI on, AI writes the text from the same picked facts.

> [!info] The butler is global (team meeting, 2026-12-10)
> The butler is not a chat page: it is one box available **on every page** ([[Chat module]]), like a global variable the whole app can call. It is the single entry point that **connects to the algorithms**: it **reads** their results (A05, A08, A18) to answer, and it **runs** actions through the same functions the pages' own buttons use, so the same checks, effort rules and stars apply. It never writes to the database by itself.

## Data in
| Data | From | Why |
|---|---|---|
| The user's message and the conversation | butler box | the command |
| The page the user is on, and what is selected (a Book, an asset, a day) | the app | "this Book", "tomorrow" need context (**decided**) |
| Tasks, sessions, Books, assets, settings | database | to find what the command is about |
| Today's plan and deadline risk | [[A05 Scheduling]] | "what should I do now?" |
| Weak topics | [[A08 Weak-point detection]] | "what am I weak at?" |
| Daily / Weekly summaries | [[A18 Progress aggregation]] | "how did I do this week?" |

## Data out
| Output | Used by |
|---|---|
| A plan: a list of actions (type, target, values) + a plain-language description | butler box |
| Executed actions + an undo log | the pages (live edit), Undo |
| Answers to study questions | butler box ([[A19 Chat context retrieval]] for answers from the user's Books) |
| Actions run through the normal algorithms | [[A05 Scheduling]], [[A06 Task understanding]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A13 File to Book conversion]], [[A14 Question picker]], [[A19 Chat context retrieval]] |
| Suggestions to send later | [[A23 Notification timing]] (bundled reminders) |

## Runs and storage
| | |
|---|---|
| **Runs when** | every butler message, on any page |
| **Reads** | Conversation, Message, the page context, Task, StudySession, Book, Asset, results of A05 / A08 / A18 |
| **Writes (where the result lives)** | ButlerAction (plan, each action, undo data), Message |

*Proposal; table names follow the database proposal in [[Q3 Progress]]; final names come from the `schema:` PR.*

## Workflow
```mermaid
flowchart TD
    M[Message] --> I[1 · Intent: rules first, AI when unsure]
    I --> K{Command or question?}
    K -- question --> A[Answer: Books with citations / general / web]
    K -- command --> F[2 · Find the targets]
    F --> P[3 · Build the action plan + description]
    P --> V[4 · Validate every action with the real checks]
    V --> SH[Show plan]
    SH --> R[5 · Read the reply: yes / change / no]
    R -- change --> P
    R -- no --> X[Cancel]
    R -- yes --> E[6 · Run actions one by one, live, logging undo]
    E --> ST{Stop?}
    ST -- yes --> UN[7 · Undo the logged actions]
    ST -- no --> D[Done + summary]
```
1. **Intent**: rule patterns first (Vietnamese and English, as today in `src/planner/chat_actions.py` — e.g. move / skip a session, add a task); the AI is asked only when no rule is sure. Output: command or question, and which area (schedule, settings, summary, content).
2. **Targets**: find the task, session, Book, asset or setting the user means — by name, by the current page, by date words ("tomorrow", "thứ 6"); several matches → ask which one (today's picker card idea).
3. **Plan**: a list of **actions from a fixed catalogue** (e.g. `move_session`, `add_task`, `set_rest_day`, `create_asset`, `change_setting`, `start_lecture`), each with its values, plus a plain-language description written by the AI from that list.
4. **Validate**: each action is dry-run through the same function the page uses (planner `check_move`, task validation, asset structure checks…). An action that would fail is removed or explained in the plan.
5. **Read the reply** (own words): rule patterns for clear yes/no ("ok", "được", "đồng ý", "không", "thôi"); the AI when unclear or when the reply asks for a change ("ok but not Sunday") → back to step 3 with the change.
6. **Run**: actions run one at a time through the normal functions, so the page updates **live**. Each action writes an **undo record** (what it changed, the old value).
7. **Stop + undo**: Stop halts before the next action; Undo reverses the logged actions in reverse order.

## Why this keeps StudyMate "not a wrapper"
- AI **never writes data directly**: it only picks actions from the catalogue and writes descriptions; the algorithms (planner, measurement, question generation…) do the work, with their own rules and limits.
- Clear commands and clear yes/no are handled by **rules without AI**.
- Every AI step goes through [[A17 AI referee]] (the plan must contain only valid catalogue actions with real targets).

## Parameters (proposals)
| Name | Start | Meaning |
|---|---|---|
| `INTENT_RULE_CONFIDENCE` | 0.85 | below this, ask the AI |
| `MAX_ACTIONS_PER_PLAN` | 20 | bigger jobs are split |
| `UNDO_KEEP` | until the chat ends (decided) | how long undo records are kept |

## Confidence score
Intent confidence (rule or AI) × target-match confidence (exact name = 1, fuzzy lower).

## AI check
[[A17 AI referee]] hard checks: every action is in the catalogue, every target exists and belongs to the user, every action passes its dry run. The AI's description must mention every action in the plan (no hidden actions).

## Connections
- Calls: [[A05 Scheduling]], [[A06 Task understanding]], [[A13 File to Book conversion]], [[A01 Asset measurement]], [[A07 Question generation]], [[A12 Lecture pattern]], [[A14 Question picker]], [[A18 Progress aggregation]] (summaries), [[A19 Chat context retrieval]], [[A23 Notification timing]] (suggestions).
- Reads: [[A05 Scheduling]], [[A08 Weak-point detection]], [[A18 Progress aggregation]].

## Existing code
`src/planner/chat_actions.py` (rules first, AI when unsure, confirm cards, picker cards), `src/orchestrator/pipeline.py` and `route.md` / `chat_intent.md` prompts (routing), `frontend/src/app/askPanelBus.ts` (open the panel from any page). Today chat never changes anything without a button press (CHT-02); the own-words confirmation replaces the button.

## Benchmark & tests
- 200 real commands (VI + EN): intent accuracy with rules only vs rules + AI; target accuracy; share of plans the user accepts unchanged.
- Tests: "move OOP to tomorrow" → one `move_session`; reply "ok but not Sunday" → plan rebuilt; reply "thôi" → nothing changes; Stop after 2 of 5 actions → Undo restores both; an invalid action never runs.

## Limitations
- Own-words confirmation can be ambiguous ("hmm ok?"); when unsure, the butler asks again instead of acting.
- Live edit depends on the UI, which comes later.
