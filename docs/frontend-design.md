# Frontend design system

> **v2 (2026-12-12, [ADR 0021](decisions/0021-v2-ui-from-design-prototype.md)).** The look now comes
> from the design team's prototype (`studymate_ui_prototype.html`): warm studio-bookshelf
> palette in `frontend/src/styles/tokens.css` (light from the prototype, a warm dark set of
> ours), each page's own stylesheet in `frontend/src/styles/modules/`. The aquarium, penguin and
> scene sections below no longer apply; the accessibility, motion and review rules still do.
> Where the prototype and the agreed decisions differ, see `docs/v2/07 Build/UI prototype conflicts.md`.

The fixed decisions for StudyMate's look and feel. Skills in `.claude/skills/` explain *how* to
design well; this file is *what* we decided. Changing anything here needs the lead's review.

## The skills and when to use them

1. **ui-ux-pro-max (the design guide for the whole UI).** Use for every page and component:
   accessibility, interaction, layout, colour, charts and motion rules. Its search tool gives
   guidance; this file's fixed decisions (tokens, fonts, scenes) win over its suggestions.
2. **taste-skill (art direction).** Use for the landing page and for a page's composition.
   StudyMate's pages are **app screens** (worked in), so follow
   `taste-skill/references/app-screens.md`. The landing page is the only "page" (read and
   scrolled) and follows the main SKILL.md run.
3. **emil-design-eng (how motion feels).** Use while building interactions: hover/press states,
   panels, toasts, transitions, timers, drag-and-drop, the penguin.
4. **web-design-guidelines (review pass).** Run **after** a page works and **before** the PR:
   "review frontend/src/pages/<area> against the web interface guidelines". Fix the findings or
   explain in the PR why not. Never use it while designing.

AI tools without skill support: open the `SKILL.md` file and follow it as instructions.

The penguin-aquarium redesign (2026-11-27) is specified in `docs/agents/agent2/` (references,
palette with contrast numbers, every asset's motion, the penguin's behaviour, the test loop).

## Shell: "tinted frame, white sheet"

- Sidebar (232px) and top bar (48px) sit on `bg-frame`, with no line between them.
  The sidebar folds to icons (64px) with the button at its bottom; folded, each icon shows its
  name on hover and keyboard focus. The choice is kept on the device (`localStorage`).
- The page is a white sheet `bg-surface` inset 8px from the right and bottom, `rounded-sheet`.
- **Tank window:** a decorative aquarium scene at the top of the sheet, different per page,
  `aria-hidden` and `pointer-events: none`. Its height is fluid (it scales with the sheet width
  from a 360px phone to a 3440px ultrawide, within a min and max), it scrolls with the page, and
  content never overlaps it. Focus pages (take exam, file reading, focus timer running) show only
  a still water line. Settings → "Aquarium scenes: lively / calm / off".
- Sidebar rows: 32px high, 16px outline icons (lucide, `strokeWidth={1.5}`), 14px labels.
  Active item = neutral grey pill `bg-surface-2`, label unchanged. Settings at the bottom.
- Phones (< 768px): sidebar becomes a bottom tab bar (icons + aria-labels); the sheet goes full width.
- Floating "Ask StudyMate" button bottom-right on every page except Chat. Pages keep `pb-20` so it
  never covers content.
  On phones (< 768px) it is a round icon button with an `aria-label`, and the penguin mascot that
  sits on it on laptops is hidden, so neither covers content at 360px.
- **The penguin actor** sits on that button on laptops: it never takes clicks
  (`pointer-events: none`), never covers content, pauses in a hidden tab, and is still under
  reduced motion. Only one animated penguin per screen; every other penguin is a still picture
  that changes pose on events.

## Tokens (`frontend/src/styles/tokens.css`)

**"Penguin exhibit" palette, 2026-11-27** (approved by Khôi): cold, white-lit grounds (glacier
frame, snow-white sheet, ice blocks), a deep pool-blue accent, and warm colours only for the
penguin, coins and rewards. Dark theme "night aquarium": deep-water navy, ice-cyan accent, aurora
in the scenes. It replaces "Bạc hà" (mint) of 2026-11-26. Every ratio is computed in
`docs/agents/agent2/palette.md` (`contrast.py`): text ≥ 4.5:1, icons ≥ 3:1, both themes.

| Role | Tailwind class | Light | Dark |
|---|---|---|---|
| Frame ground | `bg-frame` | #dbe7f0 | #040c15 |
| Page sheet | `bg-surface` | #ffffff | #0c1c2b |
| Raised block / active pill / chips | `bg-surface-2` | #ebf2f7 | #122536 |
| Hover on surface-2 | `bg-surface-3` | #dde8f0 | #1a3146 |
| Text | `text-ink` | #0b1d2e | #e4eef7 |
| Secondary text | `text-muted` | #475b6e | #94abbf |
| Form/table lines only | `border-line` | #cbd9e4 | #24394d |
| Accent (primary action, selection) | `bg-accent` / `text-accent` | #0a5b96 (pool blue) | #5cc2ec |
| Status | `text-ok` `text-warn` `text-danger` (+ `-soft` backgrounds) | green / amber / red | |
| Coins | `bg-sun` (fill only), `text-sun-ink`, `text-sun-on` (text on a sun fill) | | |
| Penguin outline in scenes | `mascot-rim` | #ffffff | #9fd9f2 |
| Scene (decorative only) | `scene-sky/ice/rock/water/deep/caustic` | | |

Course colors (user-chosen `Course.color`) are used for session cards and course dots, never for
text on white.

Each main section's **icon** has its own color,
`text-icon-{dashboard,chat,schedule,exams,library,progress,shop}` (glacier teal, tunnel blue,
kelp green, ear-patch orange, anemone rose, beak red-orange, crest gold), on the glyph only (never
a tinted square), at least 3:1 against `frame`, `surface`, `surface-2` and `surface-3` in both
themes. Labels stay `ink` / `muted`.

- `sun` is a fill only (2.07:1 on white). The coin glyph is drawn with a `sun` fill and a
  `sun-ink` stroke; text on a `sun` fill uses `sun-on`.
- Scene tokens never sit behind text, except the chat backdrop, where every message and the
  composer sit on their own `surface` / `surface-2` block (so text keeps its normal contrast).

## Type

- One family: **Be Vietnam Pro** (made for Vietnamese diacritics), weights 400/500/600/700.
- Sizes: 13 (meta), 15 (body, default), 18 (section), 24 (page title `text-2xl`), 48–72 (landing only).
- Page title: `text-2xl font-semibold tracking-tight`, one `h1` per page, sentence case.
- Numbers use tabular figures (set globally).

## Components and rules (from taste-skill house rules)

- **Buttons:** `components/ui/Button` only. Flat fill, `rounded-md` (8px), 40px high. Primary and
  secondary sit on a 3px edge in a darker tone of their fill (the only resting "shadow"
  allowed); press travels down 2px while the edge shrinks to 1px, both in 120ms. Ghost and icon
  buttons press with `scale(0.97)` (`pressable`). One primary button per view.
- **Separation by tone, not lines:** use `bg-surface-2` blocks on the sheet. Lines only on form
  fields and real tables. No shadows on resting elements (except the button edge above); shadows
  only on things that float (dialogs, menus, the Ask button/panel).
- **Banned:** glass/backdrop blur, emoji, eyebrow labels above headings, tiny uppercase
  letter-spaced labels, monospace outside code, "01 / 02" numbering, icons in tinted squares,
  rows of identical icon cards, violet/indigo, decorative blobs.
- **Allowed only in the tank window, the chat backdrop, auth/landing scenes and empty-state
  pictures:** vertical water gradients (`scene-sky` → `scene-water` → `scene-deep`) and drawn
  scene shapes (ice, rock, pebbles, bubbles, snow, aurora). Never on buttons, cards or the sheet
  itself. The aurora is cyan-green only (no violet).
- **Charts** (Progress): one question per chart, one series color (`accent`), planned vs actual =
  `surface-3` vs `accent`. No rainbow. Charts animate once on load (bars `scaleY` from the
  baseline, lines draw), ≤600ms, and are static under reduced motion.
- **Empty / loading / error:** `components/ui/States` (`EmptyState`, `Loading`, `ErrorState`).
  An empty state says what to do next and offers the button to do it.

## Motion (emil-design-eng)

| Interaction | Duration | Easing |
|---|---|---|
| Button press | 120ms (`--dur-press`) | `--ease-out` |
| Hover, chips, tooltips, menus | 160ms (`--dur-fast`) | `--ease-out` |
| Page content entry | 200ms (`--dur-page`), stagger 40ms (`--stagger`), max 6 items | `--ease-out` |
| Side panel, drawer, dialog | 240ms in (`--dur-panel`), 170ms out (`--dur-exit`) | `--ease-drawer` |
| Layout moves (reorder, tab pill, block settle) | spring 0.3s, no bounce | spring |
| Celebrations (rare, ≤1 per minute) | 600ms (`--dur-celebrate`) | spring, bounce ≤0.25 |
| Scene and penguin (decorative layer only) | 1.2–2.4s acts (`--dur-scene`), loops stop after 3 rounds | CSS keyframes / spring |

- Animate only `transform` and `opacity`. Never `transition: all`. Durations come from the
  tokens above, never raw numbers (`duration-(--dur-fast)`, not `duration-150`).
- Enter from `scale(0.95)` or more + `opacity: 0`, or a 6–24px slide, never from `scale(0)`.
- Never ease-in. **UI motion stays under 300ms**; only the decorative layer (scenes, the
  penguin) and celebrations may be longer, and they never block input.
- Exits are faster than entries (about 70 %).
- Nothing animates on keyboard-initiated or keyboard-repeated actions (typing, arrow keys,
  shortcuts).
- One loud thing at a time: a dialog, toast or celebration pauses the scene and the penguin.
  User input always wins: it jumps decorative motion to its end.
- `prefers-reduced-motion: reduce`: no travel (no entries that slide or scale, no parallax, no
  scroll links, no penguin or scene motion); opacity fades stay at 120ms (`--dur-fade`); control
  state marks (toggle knob, tab pill) move within 120ms or jump; scenes show their still frame;
  the penguin stands still and swaps poses instantly; spinners become a static mark plus text.
  `MotionConfig reducedMotion="user"` does the same for Motion components.
- Settings → "Aquarium scenes: lively / calm / off" gives everyone a pause control for the
  decorative layer (WCAG 2.2.2, 2.3.3).

## Accessibility and responsiveness

- Every control: keyboard reachable, visible focus ring (global `:focus-visible`), label or
  `aria-label`. Field limits ("at least 8 characters") are visible and linked by `aria-describedby`.
- Contrast ≥ 4.5:1 for text (tokens are chosen for this; don't put `text-muted` on `bg-surface-3`).
- Test every page at 360px and 1280px (and 3440px for the tank window), light and dark, vi and en
  (Vietnamese strings are longer), with and without reduced motion. The headless loop is in
  `docs/agents/agent2/test-loop.md` (`frontend/e2e/`).
