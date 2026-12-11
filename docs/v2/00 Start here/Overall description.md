---
tags: [plan, index]
status: in-progress
---
# Overall description

This draft will act as a overall description and navigates all changes/differences to 'StudyMate' project.

> [!info] For teammates: how to read this vault
> - **"The lead" / "you"** in these notes = the project lead who wrote the draft and answered every question. Their own notes are kept word for word (often in a folded *"original draft text"* box).
> - **Decided vs proposed**: text marked *"Decided by the lead"*, *decided* or *✔ Decided* is agreed. Everything else (formulas, numbers, data layouts, the build order) is a **proposal** to approve before building.
> - **Folders**: `00 Start here` → `01 Four questions` → `02 Core objects` → `03 Features` → `04 Algorithms` → `05 AI and system` → `06 Decisions` → `07 Build` → `99 Source`.
> - **Start with**: this note → [[Global rules]] → [[Q1 Information]]–[[Q4 Workplace]] → [[Algorithms]] and [[Data flow map]] → [[Conflicts check]] → [[Open questions]].
> - Code references point into the StudyMate repository (checked on 2026-12-10).

> [!important] Executing Claude: start here
> 1. Read [[AI instruction]] and [[About me and the project]] first.
> 2. Then read [[Global rules]]. They apply to every note below.
> 3. Before any code change, read the project's own contract: `AGENTS.md` in the root of the StudyMate code repository.
> 4. Anything still undecided is listed in [[Open questions]]. Ask the user about it; do not guess.

Major change:
- [[Q1 Information]]: How should this project receive information to guide/teach a student?
- [[Q2 Teaching]]: How can the algorithms teach/guide a student base on the information taking from Q1?
- [[Q3 Progress]]: How can we navigate the progress of a student?
- [[Q4 Workplace]]: How to show the student a simple but beautiful workplace?

## How the four questions connect
Source: the centre chain of the hand-drawn mind map, see [[Draft mind map (transcription)]].

```mermaid
flowchart LR
    Q1["Q1 · Data<br/>user · AI · file"] --> Q2["Q2 · Analyze + Supplement<br/>measure · questions · schedule · lecture"]
    Q2 --> Q3["Q3 · Accumulate → Storage → Progress<br/>Daily · Weekly · Star"]
    Q3 -. "strengths/weaknesses feed back" .-> Q2
    Q4["Q4 · Workplace<br/>Dashboard · Book whiteboard · Assets"] --- Q1
    Q4 --- Q3
```

## Map of notes
| Area | Notes |
|---|---|
| Rules for the executing Claude | [[AI instruction]] · [[Global rules]] · [[AI checking of algorithm results]] · [[Open questions]] |
| Core objects | [[Book]] · [[Asset]] · [[Task and Book link]] |
| Features | [[Lecture]] (module) · [[Chat module]] (global butler) · [[Quiz game]] · [[Exam module]] · [[Scheduling algorithm]] |
| Progress | [[Star]] · [[Measurements]] · [[Q3 Progress]] |
| Algorithms & AI | [[Algorithms]] (20 detailed notes, A01–A21, in `Algorithms/`, start with [[_How to read these notes]]) · [[Data flow map]] · [[Data flow.canvas]] · [[A17 AI referee]] · [[AI usage (API key)]] |
| Plan of work | [[Build order]] · [[Benchmark plan]] (proposals) · [[Glossary]] |
| Review | [[Conflicts check]] (conflicts between ideas and how they were settled) · [[Decisions 2026-12-11]] |
| **Build now** | [[v2 build plan]] — relay plan to 22:00 on 2026-12-12; the live status is `docs/v2/BEACON.md` in the repo |
| What is removed | [[Removed features]] |
| Source material | [[Draft mind map (transcription)]] |

## The change in one table
| Area | Today in StudyMate | After the change |
|---|---|---|
| Where knowledge lives | Library of files | [[Book]]s of [[Asset]]s on a whiteboard |
| Role of AI | most features depend on AI output | algorithms first; AI checks and helps ([[Global rules]]) |
| Progress currency | coins, shop, penguin skins | [[Star]]s tied to measured learning |
| Chat | a module of its own — the main reason the project felt like an AI wrapper | a **global butler** on every page: plans, confirms in the user's words, then the algorithms act ([[Chat module]]) |
| Teaching | chat lesson mode | the **[[Lecture]] module**: lecture → units → lessons, unit quiz, cram drill, guided solving |
| Main AI | Gemini by default | **Claude** by default ([[AI usage (API key)]]) |
| Practice | exams from files | exams from Books + the [[Quiz game]] + quiz assets from mistakes |
| Planning | tasks only, same course grouped | tasks **and** Books, subjects mixed, spare room, weekly replan ([[Scheduling algorithm]]) |
| Images | read by AI only | OCR first, AI when OCR gives up |
