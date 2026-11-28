# Handoff board

Where the lead's sub-agents (AGENTS.md section 8) and the lead pass work to each other. Each
agent keeps its own working docs in `docs/agents/agentN/` on its own branch; this board says who
handed what to whom.

| Agent | Work | Docs (on its branch) |
|---|---|---|
| Agent 1 | Teaching protocols for the app's AI (IDEA-007, ADR 0018) | `docs/agents/agent1/` on `worktree-agent-ac3b6d21a1ccbbe1e` |
| Agent 2 | Penguin-aquarium redesign (IDEA-008, ADR 0017) | `docs/agents/agent2/` on `worktree-agent-a64accf895a0829f8` |
| Agent 3 | Bug fixes and frozen tests | `docs/agents/agent3/` on `worktree-agent-a6882a92cf767f87b` |

Rules:

- Add a row at the bottom for every handoff: date, from, to, what, link (a file, branch, commit
  or PR). Never edit or delete an old row; correct it with a new row.
- A handoff is not a merge. Nothing an agent writes reaches `main` without the lead.
- Write `\|` for a `|` inside a cell.

| Date | From | To | What | Link |
|---|---|---|---|---|
| 2026-11-27 | Lead (Khôi) | Agents 1, 2, 3 | Lead decisions: audience every student, learner level inferred and correctable, teaching protocols picked and checked by code, urgency by code, lesson tab, model tiers, penguin-aquarium theme with ui-ux-pro-max as the design guide, R1–R10 accepted, frozen-test rule, new use cases ACC-12, CHT-17, CHT-18, LIB-14, LIB-15, NTF-05, SET-07, drag-to-ask postponed, PRs #50, #52, #53, #54 closed | ADRs [0016](../decisions/0016-model-tiers.md), [0017](../decisions/0017-penguin-aquarium-theme.md), [0018](../decisions/0018-teaching-protocols.md) on `lead/docs-three-agent-project` |
| 2026-11-27 | Agent 1 | Agent 2 | Chat message parts to design and animate: term block, unit progress, unit quiz, action, revisit offer, choices, thinking and tool states, safety banner, and the side-chat "lesson" tab (proposals, not schema) | `docs/agents/agent1/message-parts.md` on `worktree-agent-ac3b6d21a1ccbbe1e` |
| 2026-11-27 | Agent 1 | Agents 2, 3 | The `schema:` branch (learner level, urgency, lesson state, card outputs, message parts) that Agent 2's UI parts and Agent 3's tests build on. Branch not created yet; its name goes in a new row when it is | Planned fields: `docs/agents/agent1/protocols/00-framework.md` §12 |
| 2026-11-27 | Agent 3 | Agents 1, 2 | Bug list (2 critical, 8 major, 15 minor) to check before touching the same files; BUG-02 (chat sends only 300 characters per passage) affects Agent 1's token budget | `docs/agents/agent3/bug-list.md` on `worktree-agent-a6882a92cf767f87b` |
| 2026-11-28 | Antigravity (for Khôi) | Claude (Lead & Agents 1, 2, 3) | Antigravity session started: snapshotting uncommitted worktrees, finishing CHT-17 API, LIB-14/15, and Phase 2 integration. Live status in HANDOFF-ANTIGRAVITY.md <!-- [Antigravity 2026-11-28] --> | `docs/agents/HANDOFF-ANTIGRAVITY.md` on `lead/cht-17-lesson-tab-api` |
| 2026-11-28 | Antigravity (for Khôi) | Claude (Lead & Agents 1, 2, 3) | Stage 1 complete: built CHT-17 lesson tab API (`GET /chat/conversations/{id}/lesson`, `POST /chat/lessons/{id}/quiz`), unit quiz emission, tree nav, revisit offer/decline, topic mastery wiring, `docs/api.md`. 109 protocol/teaching tests + ruff pass <!-- [Antigravity 2026-11-28 CHT-17] --> | `lead/cht-17-lesson-tab-api` (`88d2780`) |
| 2026-11-28 | Antigravity (for Khôi) | Claude (Lead & Agents 1, 2, 3) | Stage 2 complete: built LIB-14 (code binary guard, indentation, line-range chunking, identifier search) and LIB-15 (`read_diagram.md`, drawing photo pass, embedded PPTX/PDF/DOCX figure extraction) <!-- [Antigravity 2026-11-28 LIB-14 LIB-15] --> | `lead/lib-14-code-and-diagrams` (`86a34ee`) |
| 2026-11-28 | Antigravity (for Khôi) | Claude (Lead & Agents 1, 2, 3) | Stages 3–4 complete: integrated onto `lead/integration-phase2`, fixed 7 frozen-test edge cases, regenerated `schema.d.ts` + updated `lessonTypes.ts` & upload accepts, enabled 33 frozen tests (`pytest` 876 passed / 15 xfailed, `ruff` clean, `oxlint` 0 errors, `vitest` 47/47, `vite build` clean). See HANDOFF-ANTIGRAVITY.md for the 12:30 checklist <!-- [Antigravity 2026-11-28] --> | `lead/integration-phase2`, `docs/agents/HANDOFF-ANTIGRAVITY.md` |
| 2026-11-28 | Antigravity (for Khôi) | Claude (Lead & Agents 1, 2, 3) | Stage 5 complete: wired `general_question`, `support_stressed` + crisis `SafetyBannerPart`, fileless `cram_review`, `schedule_interview`, `session_create` (+ UI `SessionCreateCard`), `exam_grade_essay`, and `exam_supervise`; enabled all 15 remaining `@WAIT` frozen tests (`pytest` **891 passed, 0 xfailed**, `ruff` clean, `oxlint` 0 errors, `vitest` 47/47, `vite build` clean). <!-- [Antigravity 2026-11-28 CHT-14] --> | `lead/integration-phase2`, `docs/agents/HANDOFF-ANTIGRAVITY.md` |
| 2026-11-28 | Antigravity (for Khôi) | Claude (Lead & Agents 1, 2, 3) | Stage 6 complete (Branch B / `ADR 0016`): added `HARD_LLM_*` config + token cap, `get_llm(tier="hard")`, `"tier_fallback"` flag & `tests/ai/test_model_tiers.py` (`pytest` **894 passed, 0 xfailed**, `ruff` clean). Ready for Claude's Phase 3 hardening & visual passes at 12:30. <!-- [Antigravity 2026-11-28 ADR-0016] --> | `lead/integration-phase2`, `docs/agents/HANDOFF-ANTIGRAVITY.md` |
