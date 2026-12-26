# Agent 2 (UI/UX): penguin-aquarium redesign, Phase 1

Phase 1 = references and a design spec only. **No app code, token or rule is changed.** The lead
(Khôi) approves the references first; nothing is built before that.

Written 2026-11-27 with Claude Code, using the `ui-ux-pro-max` skill (design guide, as the lead
decided) and `emil-design-eng` (how motion feels).

## Build status (2026-11-27, Phase 2 started after the lead's approval)

| Step | Branch | State |
|---|---|---|
| (a) tokens + rules R1–R10 in `docs/frontend-design.md` | `lead/ui-aquarium-tokens` | Done |
| (b) motion and colour faults F1–F13 (`assets-motion.md` §1) | `lead/ui-aquarium-tokens` | Done (one commit per fix or pair) |
| (c) fluid tank window, chat backdrop, penguin actor (enter → idle, reactions), scene settings | `lead/ui-aquarium-scene` (on top of the tokens branch) | First version: scenes for dashboard, schedule, exams, library, progress, shop, settings, chat; quiet tank for focus pages |
| (d) new poses (toboggan, swim, dive) used in the acts, dark-theme moonlight rim, auth entrance / landing / onboarding scenes | `lead/ui-aquarium-scene` | Done (pose review sheet: `frontend/e2e/poses.html`) |
| SET-07 scene level on the account (`StudyPreferences.aquarium_scene`, schema v1.17); chat switch stays on the device (no account field) | `lead/set-07-scene-setting-account` (scene branch + `lead/schema-teaching-protocols`) | Done (`frontend/e2e/scene-setting.mjs`) |
| (e) Agent 1's chat parts | — | Last |

Test loop: `frontend/e2e/visual.mjs` (headless Chrome via Playwright, 360/1280/3440, light/dark,
vi/en, reduced motion, axe, "penguin never takes a click", one actor, band never overlaps
content). Screenshots go to `frontend/e2e/shots/` (git-ignored).

The lead's answers to the Phase 1 questions: references and pool-blue accent approved; new tokens
yes; band fluid from 360 px to 3440 px; chat scene as a transparent layer with an on/off switch;
scene level stored on the account (device fallback until the schema field exists); R1–R10
accepted; Agent 2 draws the poses; Playwright and axe added; build order approved; drag-to-ask
postponed (fishing-line idea dropped for now).

## Files

| File | What it is |
|---|---|
| [references.md](references.md) | 33 verified references: 12 micro-interaction products, 8 real penguin exhibits, 13 motion/accessibility writings. **Approve first.** |
| [palette.md](palette.md) | "Penguin exhibit" light + "Night aquarium" dark, mapped onto every token in `tokens.css` (same names), contrast table (0 failures), the tank-window band, and a scene per page. |
| [contrast.py](contrast.py) | The script that computed the ratios (standard library only). `python docs/agents/agent2/contrast.py` |
| [assets-motion.md](assets-motion.md) | What is broken today (13 findings), the motion system (tokens, levels, layers, page chain), and every asset with trigger, motion, timing, chaining, reduced motion and the penguin. Agent 1 placeholders included. Assets in open-PR files are marked [PR]. |
| [penguin.md](penguin.md) | Cánh Cụt's state machine: page-start act per page, idle, reactions, hard rules, performance limits, drawing needs. |
| [rule-changes.md](rule-changes.md) | Every rule in `docs/frontend-design.md` this breaks, with exact new wording for the ADR. |
| [test-loop.md](test-loop.md) | How each asset is tested headless (Playwright/Chromium): 360/1280, light/dark, vi/en, reduced motion, keyboard focus, "never blocks / never covers", timings, performance. |

## The design in five lines

1. The UI is a cold, white-lit penguin exhibit: glacier frame, snow-white sheet, ice blocks, a
   deep pool-blue accent; warm colours belong only to the penguin, coins and rewards.
2. Each page has its own scene in a "tank window" band at the top of the sheet (dashboard window,
   chat tunnel, schedule ledges, exams diving board, library pebble beach, progress depth gauge,
   shop snowfall, settings keeper's door, auth iceberg). It scrolls away and never sits behind text.
3. One actor penguin per screen plays with its scene at page start, then sits on the Ask button;
   it never takes clicks, never covers content, pauses in hidden tabs, is still under reduced
   motion and hidden under 768 px.
4. One motion system: UI under 300 ms with faster exits, one loud thing at a time, user input
   always wins; only the decorative layer is longer.
5. Everything is checked headless before a PR, including "the penguin never blocks a click".

## Open PRs that block parts of the build

#53 (`m5/account-security-drag-to-ask`) holds `AppShell.tsx`, `ChatThread.tsx`, the auth pages and
`SettingsPage.tsx`, so the shell band, Ask button/panel, chat and settings wait for it. #50
(`m2/lib-04-no-translate`) holds `LibraryPage.tsx`. #52 and #54 touch no frontend visuals. Both #53
and #50 edit `en.json` / `vi.json`. Details in `assets-motion.md` §4.

## Open questions for the lead

1. **References:** approve the list? Drop B8 (Calgary, weakest)? Accept the three JavaScript-only
   guides (Material 3, Material 2, Apple HIG) as "title only"?
2. **Palette:** pool blue (`#0a5b96`) as the accent instead of teal? Or keep a teal accent with
   the new ice grounds?
3. **New tokens:** OK to add `sun-on`, `mascot-rim` and six `scene-*` tokens (additions only)?
4. **Band height:** 112 px on laptops costs space at the top of every page (it scrolls away).
   Accept, or make it 88 px everywhere?
5. **Chat:** full tunnel only in the empty state and a 32 px strip once messages exist. OK?
6. **Settings switch** "Aquarium scenes: lively / calm / off": needs a stored preference. Device
   only (`localStorage`) or a `schema:` change to `StudyPreferences` (owner: lead)?
7. **Rule changes R1–R10** (`rule-changes.md`): which go into the ADR? R10 touches IDEA-006 (Khoa).
8. **Drawing:** who draws the new poses and props (IDEA-006 open question too)?
9. **Test dependencies:** add `@playwright/test` and `@axe-core/playwright` to `devDependencies`,
   or keep scripts on the globally installed Playwright?
10. **Drag-to-ask (PR #53):** turn its line into the penguin's fishing line once #53 merges?
11. **Order of work after approval:** proposed (a) tokens + rule ADR, (b) motion fixes F1–F13 that
    are outside open PRs, (c) band + penguin state machine after #53 merges, (d) scenes page by
    page, (e) Agent 1 chat parts.
