# Rule changes for the lead's ADR

Every place this design breaks a current rule in `docs/frontend-design.md` (and one in
`AGENTS.md`), the current wording, and the exact proposed new wording. Nothing is changed yet; the
lead decides and writes the ADR (`docs/decisions/NNNN-penguin-aquarium.md`).

Line numbers refer to `docs/frontend-design.md` at commit `9e5fca1`.

## R1. Skills: add ui-ux-pro-max as the design guide

- **Current** (lines 6–15, "The three skills"): taste-skill sets the look, emil-design-eng the
  feel, web-design-guidelines the review.
- **Why it breaks**: the lead chose `ui-ux-pro-max` as the guide for the whole UI.
- **Proposed** (replace the heading and item 1):
  > ## The skills and when to use them
  >
  > 1. **ui-ux-pro-max (the design guide for the whole UI).** Use for every page and component:
  >    accessibility, interaction, layout, colour, charts and motion rules. Its search tool gives
  >    guidance; this file's fixed decisions (tokens, fonts, scenes) win over its suggestions.
  > 2. **taste-skill (art direction).** Use for the landing page and for a page's composition.
  >    App screens follow `taste-skill/references/app-screens.md`.
  > 3. **emil-design-eng (how motion feels).** …(unchanged text)…
  > 4. **web-design-guidelines (review pass).** …(unchanged text)…
- AGENTS.md §9 table gets a row for `ui-ux-pro-max` (the lead said he will update it).

## R2. Banned list: gradients and decorative shapes

- **Current** (line 70): "**Banned:** gradients, glass/backdrop blur, emoji, eyebrow labels …,
  violet/indigo, decorative blobs."
- **Why it breaks**: the scene band needs water that deepens (a gradient) and decorative shapes
  (ice, rock, bubbles, snow).
- **Proposed**:
  > - **Banned:** glass/backdrop blur, emoji, eyebrow labels above headings, tiny uppercase
  >   letter-spaced labels, monospace outside code, "01 / 02" numbering, icons in tinted squares,
  >   rows of identical icon cards, violet/indigo, decorative blobs.
  > - **Allowed only in the tank window band, auth/landing scenes and empty-state pictures:**
  >   vertical water gradients (`scene-sky` → `scene-water` → `scene-deep`) and drawn scene shapes
  >   (ice, rock, pebbles, bubbles, snow, aurora). Never behind text, never on buttons, cards or the
  >   sheet. The aurora is cyan-green only (no violet).

## R3. Motion: "everything under 300 ms"

- **Current** (lines 80–90): three durations (140 / 180 / 260 ms) and "Never ease-in. Everything
  under 300 ms."
- **Why it breaks**: the penguin acts and scene loops last 1.2–2.4 s; celebrations 600 ms; exits
  should be faster than entries; page transitions are new.
- **Proposed table and rules**:
  > | Interaction | Duration | Easing |
  > |---|---|---|
  > | Button press | 120ms (`--dur-press`) | `--ease-out` |
  > | Hover, chips, tooltips, menus | 160ms (`--dur-fast`) | `--ease-out` |
  > | Page content entry | 200ms (`--dur-page`), stagger 40ms (`--stagger`), max 6 items | `--ease-out` |
  > | Side panel, drawer, dialog | 240ms in (`--dur-panel`), 170ms out (`--dur-exit`) | `--ease-drawer` |
  > | Layout moves (reorder, tab pill, block settle) | spring 0.3s, no bounce | spring |
  > | Celebrations (rare, ≤1 per minute) | 600ms (`--dur-celebrate`) | spring, bounce ≤0.25 |
  > | Scene and penguin (decorative layer only) | 1.2–2.4s acts (`--dur-scene`), loops stop after 3 rounds | CSS keyframes / spring |
  >
  > - Animate only `transform` and `opacity`. Never `transition: all`.
  > - Enter from `scale(0.95)` or more + `opacity: 0`, or a 6–24px slide, never from `scale(0)`.
  > - Never ease-in. **UI motion stays under 300ms**; only the decorative layer (scenes, the
  >   penguin) and celebrations may be longer, and they never block input.
  > - Exits are faster than entries (about 70 %).
  > - Nothing animates on keyboard-initiated or keyboard-repeated actions (typing, arrow keys,
  >   shortcuts).
  > - One loud thing at a time: a dialog, toast or celebration pauses the scene and the penguin.

## R4. Reduced motion: "all durations to 0"

- **Current** (line 90): "`prefers-reduced-motion` sets all durations to 0 (already in tokens.css)."
- **Why it breaks**: zero-time swaps are jarring; Emil and C11 say keep opacity fades.
- **Proposed**:
  > - `prefers-reduced-motion: reduce`: no movement (no translate, scale, rotate, parallax, scroll
  >   links); fades stay at 120ms opacity only; scenes show their still frame; the penguin stands
  >   still and swaps poses instantly; spinners become a static icon plus text.
  > - Settings → "Aquarium scenes: lively / calm / off" gives the same control to everyone
  >   (WCAG 2.2.2 and 2.3.3).

## R5. "No shadows on resting elements" and the chunky button

- **Current** (lines 65–69): "Buttons: Flat fill … `pressable` (scale 0.97 on press)." and "No
  shadows on resting elements".
- **Why it breaks**: the v1.6 `chunky` button already has a resting edge (`box-shadow`) and its
  press is a 2 px travel, not a scale (F1 in `assets-motion.md`). The rule and the code disagree.
- **Proposed**:
  > - **Buttons:** `components/ui/Button` only. Flat fill, `rounded-md`, 40px high. Primary and
  >   secondary sit on a 3px edge in a darker tone of their fill (the only resting "shadow"
  >   allowed); press travels down 2px while the edge shrinks to 1px, both in 120ms. Ghost and
  >   icon buttons press with `scale(0.96)`. One primary button per view.

## R6. Palette section ("Bạc hà")

- **Current** (lines 35–54): the token table with mint values and the "Bạc hà" paragraph.
- **Proposed**: replace the table values with `palette.md` and the paragraph with:
  > **"Penguin exhibit" palette, <date>** (chosen by <lead>): cold, white-lit grounds (glacier
  > frame, snow-white sheet, ice blocks), a deep pool-blue accent, and warm colours only for the
  > penguin, coins and rewards. Dark theme "night aquarium": deep-water navy, ice-cyan accent,
  > aurora in scenes. Section icons keep their own colours (glyph only), ≥3:1 on frame, surface,
  > surface-2 and surface-3 in both themes. New tokens: `sun-on`, `mascot-rim`, `scene-*`
  > (decorative, never behind text).
- Also change line 44's accent description "(teal)" to "(pool blue)".

## R7. Shell: the tank window band

- **Current** (lines 19–31, "Shell"): describes sidebar, top bar, sheet, Ask button; no scene.
- **Proposed addition** after line 24 (the page sheet bullet):
  > - **Tank window:** a decorative scene band at the top of the sheet (112px at ≥1024px, 88px at
  >   768–1023px, none on phones), different per page, `aria-hidden` and `pointer-events: none`.
  >   It scrolls with the page. Content never overlaps it. Focus pages (take exam, file reading,
  >   focus timer running) show only a still water line.
- And extend lines 28–31 (Ask button):
  > The penguin actor sits on it on laptops; it never takes clicks (`pointer-events: none`), never
  > covers content, pauses in a hidden tab, and is still under reduced motion. Only one animated
  > penguin per screen; every other penguin is a still picture.

## R8. Charts: "one series colour"

- **Current** (lines 73–74): "one series colour (`accent`) … No rainbow." This stays. Only the
  motion is new (bars grow from the baseline, ≤600 ms, static under reduced motion). Add:
  > Charts animate once on load (bars `scaleY` from the baseline, lines draw), ≤600ms, and are
  > static under reduced motion.

## R9. Coin colour as a glyph

- **Current**: none (the coin glyph uses `text-sun` on white, 2.07:1, below 3:1).
- **Proposed** (new line under Tokens):
  > `sun` is a fill only. The coin glyph is drawn with a `sun-ink` stroke and `sun` fill; text on a
  > `sun` fill uses `sun-on`.

## R10. IDEA-006 Phase 3 page enter

- **Current** (docs/ideas.md IDEA-006 Phase 3): "Page enter (fade + 8 px slide, 180 ms)".
- **Proposed**: align to R3 (fade + 6px, 200ms, stagger 40ms max 6). This is in `docs/ideas.md`,
  so its owner (Khoa, M4) should agree.

## Not changed (kept on purpose)

- One family, Be Vietnam Pro (the ui-ux-pro-max font suggestion was for children's apps).
- Separation by tone, not lines; lines only on forms and tables.
- Contrast ≥4.5:1 text; `muted` never on `surface-3`.
- 360 px and 1280 px, light and dark, vi and en testing.
