# ADR 0021: the v2 frontend follows the design team's prototype

- **Status:** accepted (lead, 2026-12-12)
- **Replaces:** ADR 0017 (penguin aquarium look) for the UI; the frozen v1 pages of ADR 0020.

## Context

ADR 0020 froze the v1 React pages until "the new UI arrives". The v2 vault left the visual
style and the UI library open until the UI/UX design team finished (Q4 Workplace, answer sheet
2026-12-10). On 2026-12-12 the lead handed over the team's result,
`studymate_ui_prototype.html` (v7: one HTML file, vanilla JS, Tailwind from a CDN), and asked to
build the frontend from it, following the decisions already agreed wherever the two differ.

## Decision

1. **The prototype is the look.** Its warm studio-bookshelf palette, the Be Vietnam Pro font,
   the header (wordmark, live ticker, bell, page settings), the collapsible module rail, the 3D
   shelf, the whiteboard, and every page's layout are ported to the existing stack
   (React 19 + TypeScript + Vite + Tailwind v4 + TanStack Query + react-i18next). No new UI
   library: the prototype's own CSS is kept per page (`frontend/src/styles/modules/*.css`) with
   every raw colour swapped for a token.
2. **Tokens** live in `frontend/src/styles/tokens.css`: the prototype's colours for light, and a
   warm dark set of our own, because the team rules requires both themes (the prototype has no dark
   mode).
3. **Agreed decisions win over the prototype.** Where the prototype shows something the API or
   the lead's decisions do not support, the page follows the API and the decisions. Every case
   was listed in the working notes (no longer in the repository).
4. **The 3D shelf** is the prototype's canvas renderer ported to TypeScript
   (`pages/dashboard/shelfEngine.ts`), with a hidden list of the same Books for keyboards and
   screen readers. Shelf positions are a per-device preference (the API has no shelf field).
5. **New dependency:** `yjs` (13.6.33), the client side of the Yjs-compatible updates the
   server already merges with pycrdt for live co-editing of Text boxes (WP18 step 2, D13).

## Consequences

- The v1 pages, the aquarium, the mascot, the shop and the Library page are gone from the
  frontend (they stay in git history).
- `docs/old-v1/frontend-design-old-v1.md` sections about the aquarium palette and the penguin no longer apply;
  its accessibility, motion and review rules still do.
- The prototype's demo-only controls (screen height, golden-hour lighting, 3D parallax switch,
  sample files) are not ported.
