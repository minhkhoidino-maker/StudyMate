# Test loop for every asset and animation

Status: plan for Phase 2 (after the lead approves). It runs only in a browser the agent controls:
the built-in browser pane or headless Chromium through Playwright. **It never drives the user's
own keyboard or mouse.**

## 1. Setup

- Backend: `LLM_PROVIDER=stub` (AGENTS.md §6.10: no network, no key), fresh `data/` copy, then
  sign in as **"Continue as guest"** (sample courses, tasks, free time; README "Sample data").
  No real student data.
- Frontend: `npm run dev` in `frontend/` (Vite on port 5173, proxy `/api` → 8000).
- Playwright: Chromium is pre-installed and `require('playwright')` works globally. The scripts
  live **outside the app bundle** (proposal: `frontend/e2e/visual.mjs`, plain Node). Whether to add
  `@playwright/test` to `devDependencies` is an open question for the lead (AGENTS.md §2: a new
  dependency needs a reason in the PR and LOGBOOK).
- Screenshots go to `frontend/e2e/shots/<date>/` and are **not committed** (only the summary table
  goes in the PR).

## 2. The matrix

14 views: dashboard, chat (empty), chat (with messages), schedule, exams list, take exam, exam
result, library, progress, shop, settings, sign-in, landing, onboarding. Each view × 16
combinations (2 widths × 2 themes × 2 languages × 2 motion levels) = 224 shots per full run.

| Axis | Values | How it is set (no user input) |
|---|---|---|
| Width | 360 × 800, 1280 × 800 | `browser.newContext({ viewport })` |
| Theme | light, dark | The app applies the signed-in user's theme (`app/theme.ts`, `data-theme` on `<html>`), so set the guest user's theme through the settings API before the run; check `document.documentElement.dataset.theme` after load |
| Language | vi, en | `localStorage.setItem('studymate.language', lang)` before load (`frontend/src/i18n/index.ts`) |
| Motion | full, reduced | `newContext({ reducedMotion: 'reduce' \| 'no-preference' })` |

Plus two extra runs at 768 × 1024 (band height switch) and 1024 × 768.

## 3. Checks per asset type

| What | How it is tested | Pass when |
|---|---|---|
| Static look | Screenshot after the page is settled (wait for `networkidle` + 2.5 s, or call the test hook `window.__motionSettled` the build will expose) | Lead/agent review; diffs against the previous approved run with `pixelmatch` (threshold 0.1, ignore the band's ambient layer) |
| Contrast | `docs/agents/agent2/contrast.py` for tokens; in the page, axe-core (`@axe-core/playwright`, open question: dependency) `color-contrast` rule on every view | 0 violations |
| Keyboard focus | Playwright `page.keyboard.press('Tab')` (synthetic, inside the headless page only) through every control; screenshot each focused element; read `document.activeElement` | Every control reached in order, visible ring (2 px `focus` outline), no focus trapped except inside open dialogs, Esc closes dialogs/menus/panel |
| Labels | Accessibility tree snapshot (`page.accessibility.snapshot()` or the browser pane's `read_page`) | Icon-only buttons have names; the penguin and band are absent from the tree (`aria-hidden`) |
| Penguin never blocks | For the Ask button and every control near the band: `document.elementFromPoint(cx, cy)` at the control's centre, during the act (sampled every 100 ms for 2.5 s) | Always the control itself (or its child), never the penguin or bubble |
| Penguin never covers | Bounding boxes of the actor and bubble vs every element inside `<main>` except the band, sampled during the act and idle | No intersection with any text or control box |
| Hidden under 768 px | At 360 and 767 px wide: query the actor | Not rendered or `display: none` |
| Reduced motion | `reducedMotion: 'reduce'`; record `document.getAnimations()` over 3 s after load and after each interaction | Only `opacity` animations, each ≤120 ms; no running infinite animations; scene shows still frame |
| Tab hidden | Open a second page in the same context and bring it to front (`page2.bringToFront()`), or dispatch `visibilitychange` with `document.hidden` overridden | `document.getAnimations()` on the actor all `paused` or none; no greeting timer fires (spy on the bubble) |
| Durations and easing | `document.getAnimations()` → `effect.getTiming()` and `getKeyframes()` per asset | Duration and easing equal the table in `assets-motion.md` (±10 ms); animated properties only `transform` / `opacity` |
| Exit faster than entry | Open/close dialog, menu, Ask panel, toast; read timings | Exit ≈70 % of entry |
| Chaining | Playwright trace (`context.tracing.start({ screenshots: true, snapshots: true })`) of each flow; read the frame strip | The order in §2 of `assets-motion.md` holds (old page out → new in → penguin act), nothing overlaps "loud" (dialog + act, toast + bubble) |
| Interruptible | Start a penguin act, click a control at 300 ms | Click works at once; act jumps to end ≤160 ms |
| Keyboard actions | Navigate with arrow keys in menus, tabs and question nav; trigger shortcuts | No animation runs (getAnimations empty for those elements) |
| Performance | Chromium trace (`page.tracing` / CDP `Performance` metrics) with CDP `Emulation.setCPUThrottlingRate({ rate: 4 })` during each page-start act at 1280 px | No long frame over 16 ms caused by the band/penguin; ≤12 animated nodes; CLS 0 |
| Text length | vi and en screenshots side by side | No clipped or overlapping labels (Vietnamese is longer) |

## 4. Flows recorded as traces (one per area)

1. Sign in as guest → dashboard (page-start act) → schedule (ledge act) → mark a session done
   (burst, clap) → back to dashboard (short act).
2. Chat: new conversation (tunnel act) → send (bubble rise) → thinking (telescope → pencil) →
   stream → sources → action card confirm (morph) → toast.
3. Ask panel from the library: open (penguin hops to header) → lesson tab (Agent 1 placeholder) →
   close (hops back).
4. Exams: create (dialog) → take (dive, then quiet tank) → answer, navigate by keyboard (no
   motion) → submit → result (count-up → reward → coin badge roll).
5. Library: drag a file over the drop zone (Playwright `setInputFiles`; drag events synthesised in
   the page) → upload → processing → done (pebble).
6. Shop: buy an item (stub coins) → snow → penguin changes outfit.
7. Settings: theme switch (crossfade, yawn/stretch) → scenes "off" (band gone, penguin gone) →
   "calm".

Each flow runs in the 4 combinations 360/1280 × light/dark (vi), plus once in en and once with
reduced motion at 1280 dark.

## 5. The loop

1. Build one asset (or one page's scene).
2. Run its checks (§3) and its flow (§4) headless; save shots and trace.
3. Look at the shots and the trace frame strip at 1× and at 0.25× speed (Emil: slow-motion review).
4. Fix, rerun until all checks pass.
5. Run the `web-design-guidelines` review pass on the page (AGENTS.md §9, after building only).
6. Next day: replay the trace once more with fresh eyes before the PR (Emil: review the next day).
7. PR description: the pass table, a few key screenshots (light/dark × 360/1280), and the LOGBOOK
   row (AGENTS.md §8).

## 6. What is not tested automatically

- How the motion **feels** (lead review of traces and a short screen recording made inside the
  headless browser with `recordVideo`).
- Real phones (touch drag of the Ask sheet): Playwright mobile emulation only; a real-device check
  is an open question for the team.
