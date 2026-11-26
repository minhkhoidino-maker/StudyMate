# Frontend design system

The fixed decisions for StudyMate's look and feel. Skills in `.claude/skills/` explain *how* to
design well; this file is *what* we decided. Changing anything here needs the lead's review.

## The three skills and when to use them

1. **taste-skill (sets the look).** Use while designing a page. StudyMate's pages are **app
   screens** (worked in), so follow `taste-skill/references/app-screens.md`. The landing page is the
   only "page" (read and scrolled) and follows the main SKILL.md run.
2. **emil-design-eng (handles the feel).** Use while building interactions: hover/press states,
   panels, toasts, transitions, timers, drag-and-drop.
3. **web-design-guidelines (review pass).** Run **after** a page works and **before** the PR:
   "review frontend/src/pages/<area> against the web interface guidelines". Fix the findings or
   explain in the PR why not. Never use it while designing.

AI tools without skill support: open the `SKILL.md` file and follow it as instructions.

## Shell: "tinted frame, white sheet"

- Sidebar (232px) and top bar (48px) sit on `bg-frame`, with no line between them.
  The sidebar folds to icons (64px) with the button at its bottom; folded, each icon shows its
  name on hover and keyboard focus. The choice is kept on the device (`localStorage`).
- The page is a white sheet `bg-surface` inset 8px from the right and bottom, `rounded-sheet` (16px).
- Sidebar rows: 32px high, 16px outline icons (lucide, `strokeWidth={1.5}`), 14px labels.
  Active item = neutral grey pill `bg-surface-2`, label unchanged. Settings at the bottom.
- Phones (< 768px): sidebar becomes a bottom tab bar (icons + aria-labels); the sheet goes full width.
- Floating "Ask StudyMate" button bottom-right on every page except Chat. Pages keep `pb-20` so it
  never covers content.
  On phones (< 768px) it is a round icon button with an `aria-label`, and the penguin mascot that
  sits on it on laptops is hidden, so neither covers content at 360px.

## Tokens (`frontend/src/styles/tokens.css`)

| Role | Tailwind class | Light | Dark |
|---|---|---|---|
| Frame ground | `bg-frame` | #eaf4f2 | #0e1617 |
| Page sheet | `bg-surface` | #ffffff | #131d1e |
| Raised block / active pill / chips | `bg-surface-2` | #e3f1ef | #1b2829 |
| Hover on surface-2 | `bg-surface-3` | #d3e8e5 | #243334 |
| Text | `text-ink` | #0e2224 | #e8f1f0 |
| Secondary text | `text-muted` | #4f6466 | #93a8a7 |
| Form/table lines only | `border-line` | #cfe2df | #2c3c3d |
| Accent (primary action, selection) | `bg-accent` / `text-accent` | #0d7175 (teal) | #4fc9c4 |
| Status | `text-ok` `text-warn` `text-danger` (+ `-soft` backgrounds) | green / amber / red | |

Course colors (user-chosen `Course.color`) are used for session cards and course dots, never for
text on white.

**"Bạc hà" (mint) palette, 2026-11-26** (chosen by Khôi and Khoa): cool teal-tinted grounds and a teal
accent replace the warm beige and blue of v1.6. Each main section's **icon** has its own color,
`text-icon-{dashboard,chat,schedule,exams,library,progress,shop}` (teal, sky, green, amber, rose,
coral, gold), on the glyph only (never a tinted square), at least 3:1 against `frame` and
`surface-2` in both themes. Labels stay `ink` / `muted`.

## Type

- One family: **Be Vietnam Pro** (made for Vietnamese diacritics), weights 400/500/600/700.
- Sizes: 13 (meta), 15 (body, default), 18 (section), 24 (page title `text-2xl`), 48–72 (landing only).
- Page title: `text-2xl font-semibold tracking-tight`, one `h1` per page, sentence case.
- Numbers use tabular figures (set globally).

## Components and rules (from taste-skill house rules)

- **Buttons:** `components/ui/Button` only. Flat fill, `rounded-md` (8px), 40px high,
  `pressable` (scale 0.97 on press). One primary button per view.
- **Separation by tone, not lines:** use `bg-surface-2` blocks on the sheet. Lines only on form
  fields and real tables. No shadows on resting elements; shadows only on things that float
  (dialogs, menus, the Ask button/panel).
- **Banned:** gradients, glass/backdrop blur, emoji, eyebrow labels above headings, tiny
  uppercase letter-spaced labels, monospace outside code, "01 / 02" numbering, icons in tinted
  squares, rows of identical icon cards, violet/indigo, decorative blobs.
- **Charts** (Progress): one question per chart, one series color (`accent`), planned vs actual =
  `surface-3` vs `accent`. No rainbow.
- **Empty / loading / error:** `components/ui/States` (`EmptyState`, `Loading`, `ErrorState`).
  An empty state says what to do next and offers the button to do it.

## Motion (emil-design-eng)

| Interaction | Duration | Easing |
|---|---|---|
| Button press | 140ms (`--dur-press`) | `--ease-out` |
| Hover, chips, tooltips | 180ms (`--dur-fast`) | `--ease-out` |
| Side panel, drawer, dialog | 260ms (`--dur-panel`) | `--ease-drawer` |

- Animate only `transform` and `opacity`. Never `transition: all`.
- Enter from `scale(0.95)` + `opacity: 0` or a 24px slide, never from `scale(0)`.
- Never ease-in. Everything under 300ms. Nothing animates on keyboard-repeated actions (typing,
  arrow navigation).
- `prefers-reduced-motion` sets all durations to 0 (already in tokens.css).

## Accessibility and responsiveness

- Every control: keyboard reachable, visible focus ring (global `:focus-visible`), label or
  `aria-label`. Field limits ("at least 8 characters") are visible and linked by `aria-describedby`.
- Contrast ≥ 4.5:1 for text (tokens are chosen for this; don't put `text-muted` on `bg-surface-3`).
- Test every page at 360px and 1280px, light and dark, vi and en (Vietnamese strings are longer).
