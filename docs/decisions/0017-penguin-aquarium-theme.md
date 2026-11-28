# 0017. Penguin-aquarium theme, ui-ux-pro-max as the design guide, and new motion and visual rules

Date: 2026-11-27 · Status: accepted (not built) · Decider: lead (Khôi)

## Context
The UI used the "Bạc hà" (mint) palette of 2026-11-26: teal grounds, teal accent and teal icons, so
the surface steps looked alike and the pages had no scene. Cánh Cụt (PRG-08) appears in a few
places and does little (IDEA-006). The motion rules in docs/frontend-design.md ("everything under
300 ms", "reduced motion sets all durations to 0", "no shadows on resting elements") already
disagree with the code in places, and they leave no room for a scene or an acting penguin.

Agent 2 wrote the design spec on its branch `worktree-agent-a64accf895a0829f8`, in
`docs/agents/agent2/`: references, [palette.md](../agents/agent2/palette.md) (with a contrast table
computed by `contrast.py`), assets and motion, the penguin's state machine, a headless test loop,
and [rule-changes.md](../agents/agent2/rule-changes.md) (R1–R10), using the `ui-ux-pro-max` skill
as the lead asked.

## Decision
- **ui-ux-pro-max is the design guide for the whole UI.** It replaces taste-skill as "sets the
  look"; taste-skill stays for art direction of the landing page and a page's composition,
  emil-design-eng for how motion feels, web-design-guidelines for the review pass. The skill is
  installed only on the lead's machine, so **every decision it leads to is written into
  docs/frontend-design.md**; that file wins over the skill's suggestions. AGENTS.md §9 updated.
- **Theme: penguin aquarium.** Light "Penguin exhibit": a cold, white-lit exhibit (glacier frame,
  snow-white sheet, ice blocks) with a deep pool-blue accent; warm colours only for the penguin,
  coins and rewards. Dark "Night aquarium": deep-water navy, ice-cyan accent, aurora in scenes. It
  replaces "Bạc hà". Same token names as `tokens.css`; values from Agent 2's palette.md.
- **Rule changes R1–R10 accepted** (exact wording in rule-changes.md). Agent 2 edits the token,
  motion and component sections of docs/frontend-design.md in its build branch:
  - **R1** Skills: ui-ux-pro-max as the design guide (as above).
  - **R2** Banned list: gradients and drawn scene shapes (ice, rock, pebbles, bubbles, snow,
    cyan-green aurora) are allowed only in the tank-window band, auth/landing scenes and
    empty-state pictures; never behind text, on buttons, cards or the sheet. Glass, blobs and
    violet stay banned.
  - **R3** Motion: a duration table (press 120 ms, hover 160 ms, page entry 200 ms with a 40 ms
    stagger, panels 240 ms in / 170 ms out, celebrations 600 ms, scene and penguin acts 1.2–2.4 s).
    UI motion stays under 300 ms; only the decorative layer and celebrations are longer and they
    never block input. Exits faster than entries; one loud thing at a time.
  - **R4** Reduced motion: no movement, but 120 ms opacity fades stay; scenes show a still frame;
    the penguin stands still.
  - **R5** Buttons: the chunky button's 3 px resting edge is the only resting "shadow"; press
    travels 2 px. Ghost and icon buttons press with `scale(0.96)`.
  - **R6** Palette section: "Penguin exhibit" replaces "Bạc hà"; accent "pool blue"; new tokens
    `sun-on`, `mascot-rim` and `scene-*` (decorative, never behind text).
  - **R7** Shell: a decorative tank-window band at the top of the sheet (112 px at ≥ 1024 px, 88 px
    at 768–1023 px, none on phones), different per page, `aria-hidden`, no pointer events. One
    animated penguin per screen; it never takes clicks or covers content.
  - **R8** Charts: animate once on load (≤ 600 ms), static under reduced motion. One series colour
    stays.
  - **R9** `sun` is a fill only; the coin glyph uses a `sun-ink` stroke.
  - **R10** IDEA-006 Phase 3 page enter follows R3 (fade + 6 px, 200 ms, stagger 40 ms, at most 6
    items) instead of 8 px / 180 ms. This touches Khoa's IDEA-006; Agent 2 takes over its Phases
    2–3 with Khoa.
- **Aquarium scenes setting** "lively / calm / off" (R4), stored on the account, not only on the
  device (use case SET-07). The field needs a `schema:` PR by the lead.

## Options considered
- **Keep "Bạc hà" and tune it**: the grounds and the accent share one hue, so the steps stay flat.
- **Keep a teal accent with the new ice grounds** (Agent 2's question 2): rejected for pool blue,
  so the accent differs in hue from the scene water and rock.
- **taste-skill as the only look guide**: kept for composition, but it has no accessibility,
  chart or motion rules for app screens.

## Consequences
- Not changed on purpose: one font family (Be Vietnam Pro), separation by tone, contrast ≥ 4.5:1
  for text, testing at 360 px and 1280 px in light, dark, vi and en.
- Every asset is checked headless before its PR (Agent 2's test-loop.md), including "the penguin
  never blocks a click".
- PR #53 (drag-to-ask) was closed, so the shell, Ask panel and settings files are no longer
  blocked by it; drag-to-ask is postponed as IDEA-009.
- Open from Agent 2's questions, for the build PRs: the band height on laptops, the chat tunnel
  size, who draws new poses, and whether Playwright joins `devDependencies` (a new dependency
  needs its reason in the PR and LOGBOOK).
