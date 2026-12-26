---
tags: [plan, feature, Q2, ai]
aliases: [Butler, Global chat]
---
# Chat — the global butler

> [!important] Why this changed (your words, 2026-12-10)
> The chat module is what made StudyMate a "bad product": it turned the whole project into a **wrapper for an AI**. So chat is **no longer a module of its own**. It becomes a **global feature**: an AI chat box that **flows around the whole project** and helps like a **butler waiting for commands**. Teaching moves to the [[Lecture]] module.

## What the butler is
- A chat box available **on every page** (today's floating "Ask StudyMate" side panel, `frontend/src/app/askPanelBus.ts`, is the starting point).
- The **full chat page stays**, but it is reached by **expanding the chat box** (with an animation/event — UI later).
- **Claude is the main AI** behind it ([[AI usage (API key)]]).

## What it does on command
| Area | Examples |
|---|---|
| **Schedule** | add / move / skip missions and tasks, make a plan, set rest days, change priorities — all through [[A05 Scheduling]] |
| **Settings** | change page or account settings ([[Q4 Workplace#Settings on every page]]) |
| **Summaries** | summarize a Book, an asset, today's or this week's progress |
| **Create / edit content** | create Books, assets, tasks, quizzes; start a lecture or the [[Quiz game]] |
| **Study questions** | explain a concept, answer from the user's Books with citations ([[A19 Chat context retrieval]]), general questions, web search |

## More decisions (2026-12-10)
- **Knows the page**: the butler is given the current page and selection, so "this Book" or "move this to tomorrow" works without naming it.
- **Suggests sometimes**: small suggestions at the right moments (e.g. "3 missions left today — move one?"); the user can turn them off.
- **Never, even on command**: **delete Books or assets** (the user deletes by hand) and **change the account or AI key**.
- **Graded work is allowed**: the butler does what the student asks, including graded work. *This reverses today's rule (CHT-05: chat politely declines "write my lab report"; see `src/safeguards/policy.py`).* The "answer or learn?" chip stays.
- **Safeguard against looking like a wrapper ("Books first + learn nudge")**: the butler answers **from the user's Books first, with citations**; when it does graded work, it **also offers a lesson or quiz** on that topic and **logs the topic to weak points** ([[A08 Weak-point detection]]).
- **When the user's Books don't cover a question**: answer from **general AI knowledge, clearly labelled** "not from your Books", and/or **search the web with cited results**.

- **Without AI** (No-AI mode, no key, quota used up): the **butler is off**, greyed out "Needs AI", like Claude out of tokens; every page still works by hand (decided 2026-12-11, [[Decisions 2026-12-11]] D10 — replaces "rule commands still work").
- **Suggestion triggers**: missions left late in the day · a deadline at risk (when the deadline check breaks rules or warns) · a weak topic before an exam (suggest a cram drill / Quiz game) · a scheduled Book not touched for days.
- **Conversations**: before chatting, the user **chooses to continue an old chat or start a new one**.

- **Summaries**: algorithms pick the facts (key terms, progress counts, what's due); AI writes the sentences, checked by [[A17 AI referee]].
- **Several jobs in one command** (e.g. "make a Book from this file, schedule it, and quiz me tomorrow") → **one plan, confirmed once**.
- **Visible action history**: every butler action is listed for the user, with Undo where still possible.
- **Undo window**: a butler change can be undone **until that chat ends**.
- **Undo of a creation**: Undo **may remove what the butler itself created in that chat** — the one exception to "never delete Books or assets".
- **Shared Books**: Undo reverts **only the butler's own changes** and keeps other members' later edits (uses version history).
- **Answer-key searches** (exam solutions, homework answers on the web) are **allowed**, consistent with graded work being allowed (today's code blocks them in `src/safeguards/policy.py`).

- **System messages** (rules broken for a deadline, lecture updated, replan moved things, suggestions) go to the **notification bell**, and the butler **also mentions the important ones**.

## How it acts: plan → confirm in your own words → live edit
```mermaid
flowchart LR
    C[User command] --> P[Butler describes its plan, like Claude does]
    P --> R[User answers in their own sentence]
    R --> Q{Confirmed?}
    Q -- yes --> L[Live edit: user watches the asset / schedule change]
    Q -- changed --> P
    Q -- no --> X[Nothing changes]
    L --> S{Stop pressed?}
    S -- yes --> U[Stop + undo what was done]
    S -- no --> D[Done: summary of changes]
```
1. **Describe the plan first** — like Claude does: what it will create, move or change.
2. The user **confirms with their own sentence** (no fixed button text), e.g. "ok but not on Sunday".
3. **Live edit**: the user **sees the change happen** — the asset being built, the schedule moving.
4. **Stop + undo**: a Stop button halts it, and what was already done can be undone.

## Keeping it "not a wrapper"
The butler **understands and explains**; the **algorithms do the work**. Every change goes through the same functions the pages use (planner, Book/asset creation, measurement, question generation), so the rules, checks and limits still apply. Command understanding is **rules first, AI when unsure** — the pattern already used by today's chat actions (`src/planner/chat_actions.py`). Proposed design: [[A20 Butler commands]].

## Kept from today's chat
- Answers with **citations** to the user's files (now Books/assets), safety checks (`src/safeguards/`), web answers, general answers, conversation history (rename, search, pin, delete) on the expanded chat page.
- The **learner-level chip** and **"answer or learn?"** (decided 2026-12-10).
- Attaching an asset or Book to ask about a method in it ([[A19 Chat context retrieval]]).

## Today's chat extras (decided 2026-12-10)
| Extra (today's use case) | Butler |
|---|---|
| Rate an answer (CHT-09) | **kept** |
| Suggested prompts from deadline rules (CHT-13) | **kept** |
| Quiz in chat (CHT-06) | **kept** (the [[Quiz game]] also exists) |
| Side chat (CHT-19) | **kept** |
| Create an exam from chat (EXM-15) | **kept** |
| Explanation level toggle (CHT-10) | **removed** |
| "Why this answer?" panel (CHT-11) | **removed** |
| Voice input (CHT-12) | **removed** |

## Moved out of chat
- Teaching (lesson / cram / guided solving) → the [[Lecture]] module.
- Chat's own lesson tab → removed ([[Removed features]]).

> [!note] Existing code
> `src/chat/`, `src/orchestrator/` (`pipeline.py`, `handlers.py`, `course.py`, `teaching.py`), `src/planner/chat_actions.py`, frontend `frontend/src/pages/chat/` (`ChatPage.tsx`, `SideChatPanel.tsx`) and `frontend/src/app/askPanelBus.ts`.
