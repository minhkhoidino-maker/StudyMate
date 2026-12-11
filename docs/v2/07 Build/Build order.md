---
tags: [plan, proposal]
status: proposed
---
# Build order (proposal)

> [!danger] Replaced on 2026-12-11 by [[v2 build plan]] (deadline 22:00 on 2026-12-12, relay work). Kept for history.

> [!warning] Proposal by Claude (2026-12-10), not decided
> An order of work that respects the dependencies in [[Data flow map]]: each phase only needs what earlier phases built. The executing Claude shows this to the user before starting. Phases marked 🔒 wait for an answer in [[Open questions]].

> [!check] Scope (decided 2026-12-10)
> **No fixed deadline. Every part is a must** — nothing is dropped if time runs short. The user checks progress along the way.

```mermaid
flowchart LR
    P0[0 · Read + baseline] --> P1[1 · Data model: Book, Asset, stars]
    P1 --> P2[2 · Files → Books]
    P2 --> P3[3 · Measurement + blend]
    P3 --> P4[4 · Questions, grading, weak points]
    P4 --> P5[5 · Stars, milestones, progress]
    P3 --> P6[6 · Planner extension + task link]
    P4 --> P6
    P2 --> P7[7 · Organize + lecture + chat attach]
    P5 --> P8[8 · Quiz game]
    P4 --> P8
    P1 --> P9["9 · UI: whiteboard, cards 🔒"]
    P9 --> P10[10 · Removals]
    ALL[A17 referee] -. built in phase 1, used from phase 2 on .-> P2
```

| Phase | What | Algorithms | Waits for |
|---|---|---|---|
| 0 | Read `AGENTS.md`, the docs and this vault; run all tests; record a baseline | — | — |
| 1 | Database: Book, Asset (all formats), arrows, star events, answer log, referee log; migrations; **the AI referee skeleton** | [[A17 AI referee]] | — |
| 2 | File/image/XLSX/video → Book or Asset; "has a file" dialog; web course → Book; "Unsorted" Course | [[A13 File to Book conversion]], [[A03 OCR and image understanding]] | OCR engine choice (benchmark, then ask) |
| 3 | Measurement of assets and exams; rating blend | [[A01 Asset measurement]], [[A10 Rating blend]], [[A09 Exam difficulty]] | labelled benchmark set |
| 4 | Question generation from assets; grading (incl. comparison); weak points; reminders (review + quiz asset) | [[A07 Question generation]], [[A16 Answer grading]], [[A08 Weak-point detection]] | — |
| 5 | Star rewards, milestones, Daily/Weekly, streak | [[A15 Star rewards]], [[A04 Star milestones]], [[A18 Progress aggregation]] | streak milestone; [[A22 Study time counting]] |
| 6 | Planner: Books, new rules, spare-room reserve, deadline check + rule breaking, weekly replan, pull-forward; task understanding | [[A05 Scheduling]], [[A06 Task understanding]] | conflicts in [[A05 Scheduling]] resolved with the user |
| 6b | Book sharing: roles (owner / editor / viewer), trash (30 days), asset version history, live co-editing in two steps (soft lock per asset, then CRDT merge for Text boxes) | — (new system piece; propose the sync approach first) | — |
| 7 | Organize button, graph view data, Lecture module (units, lessons, unit quiz, cram drill, guided solving), global butler ([[A20 Butler commands]]), chat attachments, switch main AI to Claude | [[A02 Organize and connect]], [[A12 Lecture pattern]], [[A19 Chat context retrieval]] | — (UI part waits for phase 9) |
| 8 | Quiz game | [[A14 Question picker]] | 🔒 AI check per question or per session |
| 9 | UI: Dashboard Book cards, whiteboard, asset editors, Books tab | — | 🔒 visual style, UI library (wait for the UI/UX design team) |
| 10 | Remove coins, shop, mascot, aquarium, Library page, chat lesson mode — after showing the list to the user | — | user approval of the list ([[Removed features]]) |

Every phase ends with: tests, a benchmark with limitations ([[AI instruction]]), a LOGBOOK entry where `AGENTS.md` requires it.
