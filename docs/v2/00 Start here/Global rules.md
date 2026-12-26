---
tags: [plan, rules]
---
# Global rules

These apply to every feature in [[Overall description]]. They come from the user's notes, the mind map ([[Draft mind map (transcription)]]) and the user's answers.

1. **Algorithms first.** "Wherever an algorithm can be used, add it; limit AI doing the work" (mind map note). The previous version was graded a "bad product" for being an AI wrapper ([[About me and the project]]).
2. **AI checks algorithm results with low confidence when AI is available** (was "every result"; changed 2026-12-11, [[Decisions 2026-12-11]] D7). See [[AI checking of algorithm results]].
3. **Every algorithm has a confidence score** and measurements of when AI gives the better result.
4. **Every finished function/feature/module/algorithm** needs a benchmark, detailed limitations and test cases ([[AI instruction]]).
5. **AI never acts on its own guess.** AI creates assets only when the user commands it ([[Asset]]). AI does not change asset content when its job is only to reposition ([[AI usage (API key)]]).
6. **Respect the user's own assets.** If the user asks AI not to touch an asset, AI works on a copy ([[Lecture]]).
7. **Reuse what exists.** Read the existing code before changing it; extend instead of rewriting where the notes say so (e.g. [[Scheduling algorithm]]).
8. **Ask, do not guess.** Missing or unclear → ask the user. `...` used outside a sentence means the user wants you to fill the gap ([[AI instruction]]); propose and ask before building.
9. **Without AI, everything still works.** No key or quota used up → algorithms alone, with confidence scores ([[AI checking of algorithm results]]).
10. **AI says what it will do.** Before acting, AI shows a small description of what it is going to do/change, but is not limited to hard-coded templates ([[AI usage (API key)]]).
11. **The butler plans before it acts.** It describes what it will do, the user confirms in their own words, the algorithms do the work live, and Stop + undo is always possible ([[Chat module]], [[A20 Butler commands]]).
12. **No-AI mode switch.** A switch turns AI off for the account; the whole app must still work with algorithms only — proof that StudyMate is not an AI wrapper ([[AI checking of algorithm results]]).
14. **Relay work.** Every AI session follows `docs/v2/INSTRUCTIONS.md` in the repo and leaves a checkpoint in `docs/v2/BEACON.md` ([[Decisions 2026-12-11]] D2–D3).
13. **Decided vs proposed.** Only what the user wrote or answered is decided; designs by Claude are proposals to approve first ([[AI instruction]]).

## How the rules fit together
```mermaid
flowchart LR
    IN[Input] --> ALG[Algorithm<br/>result + confidence]
    ALG --> AV{AI available?}
    AV -- no --> OUT[Use algorithm result]
    AV -- yes --> REF[AI referee<br/>A17]
    REF --> OUT2[Keep algorithm unless<br/>measurements say AI is better]
    OUT --> LOG[(Log, hidden from user)]
    OUT2 --> LOG
```
