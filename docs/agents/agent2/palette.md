# Palette: "Penguin exhibit" (light) and "Night aquarium" (dark)

Status: proposal. No token is changed yet. Same token names as `frontend/src/styles/tokens.css`,
so components need no rewrite. Four **new** tokens are proposed at the end (additions only).

## The idea in one paragraph

A penguin exhibit is cold, bright and clean: snow-white light from above (B1–B3), pale ice and
grey-blue rock (B3, B4), water that turns from ice-blue at the surface to deep blue below (B1, B6),
and only one warm colour, the penguin's orange beak and ear patch. So the UI is **cold blues and
white**, the sheet stays **snow-white**, separation comes from **ice-tone steps**, the accent is
**deep pool blue**, and **warm colours belong to the penguin, coins and rewards only**. At night
the exhibit dims to low blue light with the **aurora projection** of Penguin Cove (B6): the dark
theme is deep-water navy with a bioluminescent cyan accent.

Why it beats "Bạc hà" (mint): mint used teal for everything (grounds, accent, icons), so the steps
looked alike and there was no scene. Here the **grounds are neutral ice**, the **accent is a
different hue (blue)** from the **scene water (lighter blue) and rock (slate)**, and the warm
penguin colours stand out because nothing else in the UI is warm. The variety comes from the
per-page scene band (below), not from tinting every surface.

## Every token, light and dark

Old = current value in `tokens.css`. New = proposed. "Why" ties it to the exhibit references
(B1–B8 in `references.md`).

### Ground, surfaces, ink

| Token | Old light | **New light** | Old dark | **New dark** | Why |
|---|---|---|---|---|---|
| `--color-frame` | #eaf4f2 | **#dbe7f0** | #0e1617 | **#040c15** | Glacier shade around the tank; light: a clearer step from the white sheet (1.26:1; mint was 1.12:1). Dark: the darkest water behind the glass. |
| `--color-surface` | #ffffff | **#ffffff** | #131d1e | **#0c1c2b** | Snow-white sheet under even top light (B2 fresh snow). Dark: night water. |
| `--color-surface-2` | #e3f1ef | **#ebf2f7** | #1b2829 | **#122536** | Pale ice block. Neutral blue-grey, not tinted teal. |
| `--color-surface-3` | #d3e8e5 | **#dde8f0** | #243334 | **#1a3146** | Ice in shade (hover on ice). |
| `--color-ink` | #0e2224 | **#0b1d2e** | #e8f1f0 | **#e4eef7** | Deep-water navy ink; dark: moonlit snow. |
| `--color-muted` | #4f6466 | **#475b6e** | #93a8a7 | **#94abbf** | Wet slate rock (B4 cliffs). |
| `--color-line` | #cfe2df | **#cbd9e4** | #2c3c3d | **#24394d** | Frost line on glass; forms and tables only. |

### Accent and focus

| Token | Old light | **New light** | Old dark | **New dark** | Why |
|---|---|---|---|---|---|
| `--color-accent` | #0d7175 | **#0a5b96** | #4fc9c4 | **#5cc2ec** | Deep pool blue seen through the acrylic (B1, B6). Dark: bioluminescent ice-cyan. Still not violet or indigo. |
| `--color-accent-hover` | #095a5d | **#084878** | #74d7d3 | **#86d4f3** | One step deeper / brighter. |
| `--color-accent-ink` | #ffffff | **#ffffff** | #062224 | **#04121e** | Text on accent. |
| `--color-accent-soft` | #d8eeec | **#dcebf6** | #143536 | **#0e3148** | Selected row, chips. |
| `--color-focus` | #0d7175 | **#0a5b96** | #74d7d3 | **#86d4f3** | Focus ring = accent (≥3:1 on every ground). |

### Status

| Token | Old light | **New light** | Old dark | **New dark** |
|---|---|---|---|---|
| `--color-ok` | #1d7a46 | **#17764a** | #5cc48a | **#5ccb8f** |
| `--color-ok-soft` | #e1f1e7 | **#dff1e7** | #173326 | **#123326** |
| `--color-warn` | #a86a08 | **#9a5800** | #e3a94a | **#f0b257** |
| `--color-warn-soft` | #f8ecd5 | **#fbebd3** | #3a2c12 | **#3a2a10** |
| `--color-danger` | #c2352b | **#bd3128** | #f07a70 | **#f5847b** |
| `--color-danger-soft` | #f9e2df | **#fbe3e0** | #3d1c19 | **#3e1b19** |

Status colours stay green / amber / red (meaning first); only small shifts so they sit on the
cooler grounds and pass 4.5:1 on their own soft backgrounds.

### Section icons (glyph only, never a tinted square)

| Token | Old light | **New light** | Old dark | **New dark** | Exhibit link |
|---|---|---|---|---|---|
| `--color-icon-dashboard` | #008a8c | **#0a7189** | #4fc9c4 | **#4fd0df** | Glacier teal |
| `--color-icon-chat` | #1667d9 | **#1f5fc4** | #6fb2ff | **#7fb4ff** | Tunnel water blue (B1) |
| `--color-icon-schedule` | #16924f | **#19804c** | #5cc48a | **#5ccb8f** | Kelp / pine green |
| `--color-icon-exams` | #c46a00 | **#b95600** | #e3a94a | **#f0a95a** | King penguin ear-patch orange |
| `--color-icon-library` | #c4337a | **#b8336f** | #ec8db8 | **#f08fbd** | Anemone rose |
| `--color-icon-progress` | #dc3f2e | **#cc3b2b** | #ff8a7d | **#ff8b7e** | Gentoo beak red-orange |
| `--color-icon-shop` | #b37a00 | **#9a6a00** | #ffc53d | **#ffc848** | Rockhopper crest gold (B7) |

### Fun colours (coins, streaks, rewards, the mascot's world)

| Token | Old light | **New light** | Old dark | **New dark** | Note |
|---|---|---|---|---|---|
| `--color-sun` | #f5b40a | **#f2a516** | #ffc53d | **#ffc848** | Coin fill. A **fill only**, never a lone glyph on white (2.07:1). The coin icon gets a `sun-ink` stroke. |
| `--color-sun-ink` | #6b4700 | **#573600** | #ffe2a0 | **#ffe2a0** | Coin numbers on `sun-soft` / surface. |
| `--color-sun-soft` | #fff2c7 | **#fff1cc** | #3a2e0c | **#38290a** | |
| `--color-coral` | #f2685a | **#b5372a** | #ff8a7d | **#ff8b7e** | Streak flame. Darker in light because MascotCard uses it as **text** (old value was 3.04:1, too low for text). Built 2026-11-27: #c03d2b failed on `coral-soft` (4.40:1, found by axe on the shop), so #b5372a. |
| `--color-coral-soft` | #fde3df | **#fde4df** | #3d1f1b | **#3e1f1b** | |
| `--color-mint` | #1fae8c | **#13906f** | #4fd1ae | **#4fd6b0** | Boosts (icon use). |
| `--color-mint-soft` | #d8f4ec | **#d9f2ea** | #13352c | **#10352c** | |
| `--color-sea` | #2c7fd8 | **#1565b0** | #6fb2ff | **#7fb4ff** | Links in the mascot card ("Go to shop" is text: old light was 4.09:1 on white and 3.40:1 on `sea-soft`, where it actually sits). |
| `--color-sea-soft` | #dcecfb | **#dbeaf7** | #16293f | **#132c45** | Mascot card ground. |

### The penguin and outfits

| Token | Old light | **New light** | Old dark | **New dark** | Note |
|---|---|---|---|---|---|
| `--color-mascot-body` | #2c3648 | **#1e2838** | #46536b | **#5b6e8a** | Light: true penguin black-blue. Dark: lifted so the body reads on the dark grounds (3.3–3.8:1); on scene water the `mascot-rim` outline carries it. |
| `--color-mascot-belly` | #ffffff | **#ffffff** | #eef2f6 | **#edf2f7** | |
| `--color-mascot-beak` | #f6a429 | **#f39a1d** | #ffb340 | **#ffbb55** | The one warm colour. ≥3:1 against the body in both themes. |
| `--color-mascot-ink` | #1b1f27 | **#141a24** | #161a21 | **#10151d** | Eyes. |
| `--color-mascot-blush` | #f6a6ae | **#f4a3ad** | #e98d97 | **#e88f9a** | |
| `--color-snow` | #ffffff | **#ffffff** | (same) | **#ffffff** | Outfits: unchanged. |
| `--color-berry` | #d9413b | **#d9413b** | (same) | **#d9413b** | |
| `--color-pine` | #2f9e5b | **#2f9e5b** | (same) | **#2f9e5b** | |
| `--color-gold` | #e7b23a | **#e7b23a** | (same) | **#e7b23a** | |

### Shape and motion tokens (names kept)

| Token | Old | **New** | Why |
|---|---|---|---|
| `--radius-sm` | 8px | **8px** | Unchanged. |
| `--radius-md` | 12px | **12px** | Unchanged. |
| `--radius-sheet` | 22px | **22px** | Unchanged (the "tank glass" corner). |
| `--ease-out` | cubic-bezier(0.23, 1, 0.32, 1) | **same** | Entries, presses. |
| `--ease-in-out` | cubic-bezier(0.77, 0, 0.175, 1) | **same** | Things moving on screen (tab pill, calendar block drag settle). |
| `--ease-drawer` | cubic-bezier(0.32, 0.72, 0, 1) | **same** | Ask panel, dialogs, sheets. |
| `--dur-press` | 140ms | **120ms** | Press should feel instant (Emil: 100–160 ms). |
| `--dur-fast` | 180ms | **160ms** | Hover, chips, tooltips, menus. |
| `--dur-panel` | 260ms | **240ms** | Panels, dialogs, drawers; exits use 70 % (≈170 ms). |

New motion tokens are listed in `rule-changes.md` (R3) because they need the lead's ADR.

### Proposed new tokens (additions, no renames)

| Token | Light | Dark | Use |
|---|---|---|---|
| `--color-sun-on` | #573600 | #2a1c00 | Text on a `sun` fill (shop "Buy" button). Fixes a current bug: today dark `sun-ink` on `sun` is 1.25:1 (shop buy button in dark mode). |
| `--color-mascot-rim` | #ffffff | #9fd9f2 | A 1.5 px outline on the penguin in scenes (moonlight rim at night). |
| `--color-scene-sky` / `-ice` / `-rock` / `-water` / `-deep` / `-caustic` | #f4f8fb / #e6f0f7 / #9aabb9 / #7fb6dc / #2f6f9f / #ffffff | #0a1726 / #1a3047 / #31465b / #0f3a5c / #061a2c / #4fd0df | The scene band only. Decorative, `aria-hidden`, **never behind text**. Caustic = the moving light pattern on the water (aurora cyan at night). |

## Computed contrast ratios

Computed with `docs/agents/agent2/contrast.py` (standard WCAG 2.x relative luminance; run it to
reproduce). Text needs 4.5:1, icons and other non-text UI 3:1. **Result: 0 failures, both themes.**

### Light (day exhibit)

| Foreground | Background | Ratio | Needs | Result |
|---|---|---|---|---|
| `ink` #0b1d2e | `frame` #dbe7f0 | 13.58:1 | 4.5:1 text | pass |
| `ink` #0b1d2e | `surface` #ffffff | 17.08:1 | 4.5:1 text | pass |
| `ink` #0b1d2e | `surface-2` #ebf2f7 | 15.11:1 | 4.5:1 text | pass |
| `ink` #0b1d2e | `surface-3` #dde8f0 | 13.73:1 | 4.5:1 text | pass |
| `ink` #0b1d2e | `accent-soft` #dcebf6 | 14.04:1 | 4.5:1 text | pass |
| `muted` #475b6e | `frame` #dbe7f0 | 5.59:1 | 4.5:1 text | pass |
| `muted` #475b6e | `surface` #ffffff | 7.02:1 | 4.5:1 text | pass |
| `muted` #475b6e | `surface-2` #ebf2f7 | 6.21:1 | 4.5:1 text | pass |
| `accent` #0a5b96 | `surface` #ffffff | 7.12:1 | 4.5:1 text | pass |
| `accent` #0a5b96 | `surface-2` #ebf2f7 | 6.30:1 | 4.5:1 text | pass |
| `accent` #0a5b96 | `frame` #dbe7f0 | 5.66:1 | 4.5:1 text | pass |
| `accent` #0a5b96 | `accent-soft` #dcebf6 | 5.85:1 | 4.5:1 text | pass |
| `accent-ink` #ffffff | `accent` #0a5b96 | 7.12:1 | 4.5:1 text | pass |
| `accent-ink` #ffffff | `accent-hover` #084878 | 9.51:1 | 4.5:1 text | pass |
| `ok` #17764a | `surface` #ffffff | 5.64:1 | 4.5:1 text | pass |
| `ok` #17764a | `ok-soft` #dff1e7 | 4.80:1 | 4.5:1 text | pass |
| `warn` #9a5800 | `surface` #ffffff | 5.57:1 | 4.5:1 text | pass |
| `warn` #9a5800 | `warn-soft` #fbebd3 | 4.75:1 | 4.5:1 text | pass |
| `danger` #bd3128 | `surface` #ffffff | 5.78:1 | 4.5:1 text | pass |
| `danger` #bd3128 | `danger-soft` #fbe3e0 | 4.72:1 | 4.5:1 text | pass |
| `sun-ink` #573600 | `sun-soft` #fff1cc | 9.68:1 | 4.5:1 text | pass |
| `sun-ink` #573600 | `surface` #ffffff | 10.86:1 | 4.5:1 text | pass |
| `sun-on` #573600 | `sun` #f2a516 | 5.26:1 | 4.5:1 text | pass |
| `coral` #b5372a | `surface` #ffffff | 5.92:1 | 4.5:1 text | pass |
| `coral` #b5372a | `surface-2` #ebf2f7 | 5.24:1 | 4.5:1 text | pass |
| `coral` #b5372a | `coral-soft` #fde4df | 4.89:1 | 4.5:1 text | pass |
| `coral` #b5372a | `sea-soft` #dbeaf7 | 4.83:1 | 4.5:1 text | pass |
| `sea` #1565b0 | `surface` #ffffff | 5.97:1 | 4.5:1 text | pass |
| `sea` #1565b0 | `sea-soft` #dbeaf7 | 4.86:1 | 4.5:1 text | pass |
| `mint` #13906f | `surface` #ffffff | 4.00:1 | 3.0:1 icon/UI | pass |
| `surface` #ffffff | `ink` #0b1d2e | 17.08:1 | 4.5:1 text | pass |
| `focus` #0a5b96 | `surface` #ffffff | 7.12:1 | 3.0:1 icon/UI | pass |
| `focus` #0a5b96 | `frame` #dbe7f0 | 5.66:1 | 3.0:1 icon/UI | pass |
| `focus` #0a5b96 | `surface-2` #ebf2f7 | 6.30:1 | 3.0:1 icon/UI | pass |
| `mascot-body` #1e2838 | `frame` #dbe7f0 | 11.80:1 | 3.0:1 icon/UI | pass |
| `mascot-body` #1e2838 | `surface` #ffffff | 14.83:1 | 3.0:1 icon/UI | pass |
| `mascot-beak` #f39a1d | `mascot-body` #1e2838 | 6.68:1 | 3.0:1 icon/UI | pass |
| `icon-dashboard` #0a7189 | `frame` / `surface-2` / `surface-3` / `surface` | 4.47 / 4.97 / 4.52 / 5.62 | 3.0:1 icon | pass |
| `icon-chat` #1f5fc4 | same four | 4.78 / 5.32 / 4.83 / 6.01 | 3.0:1 icon | pass |
| `icon-schedule` #19804c | same four | 3.95 / 4.39 / 3.99 / 4.96 | 3.0:1 icon | pass |
| `icon-exams` #b95600 | same four | 3.80 / 4.23 / 3.84 / 4.78 | 3.0:1 icon | pass |
| `icon-library` #b8336f | same four | 4.46 / 4.97 / 4.51 / 5.61 | 3.0:1 icon | pass |
| `icon-progress` #cc3b2b | same four | 3.95 / 4.39 / 3.99 / 4.97 | 3.0:1 icon | pass |
| `icon-shop` #9a6a00 | same four | 3.77 / 4.19 / 3.80 / 4.73 | 3.0:1 icon | pass |
| `mascot-body` #1e2838 | `scene-ice` #e6f0f7 | 12.83:1 | 3.0:1 | pass |
| `mascot-body` #1e2838 | `scene-water` #7fb6dc | 6.80:1 | 3.0:1 | pass |
| `mascot-rim` #ffffff | `scene-deep` #2f6f9f | 5.39:1 | 3.0:1 | pass |

Tone steps (information, no minimum): `sun`/`surface` 2.07 (fill only), `line`/`surface` 1.44,
`surface-2`/`surface` 1.13, `frame`/`surface` 1.26, `surface-3`/`surface-2` 1.10.

### Dark (night aquarium)

| Foreground | Background | Ratio | Needs | Result |
|---|---|---|---|---|
| `ink` #e4eef7 | `frame` #040c15 | 16.72:1 | 4.5:1 text | pass |
| `ink` #e4eef7 | `surface` #0c1c2b | 14.69:1 | 4.5:1 text | pass |
| `ink` #e4eef7 | `surface-2` #122536 | 13.30:1 | 4.5:1 text | pass |
| `ink` #e4eef7 | `surface-3` #1a3146 | 11.37:1 | 4.5:1 text | pass |
| `ink` #e4eef7 | `accent-soft` #0e3148 | 11.52:1 | 4.5:1 text | pass |
| `muted` #94abbf | `frame` #040c15 | 8.27:1 | 4.5:1 text | pass |
| `muted` #94abbf | `surface` #0c1c2b | 7.26:1 | 4.5:1 text | pass |
| `muted` #94abbf | `surface-2` #122536 | 6.58:1 | 4.5:1 text | pass |
| `accent` #5cc2ec | `surface` #0c1c2b | 8.53:1 | 4.5:1 text | pass |
| `accent` #5cc2ec | `surface-2` #122536 | 7.73:1 | 4.5:1 text | pass |
| `accent` #5cc2ec | `frame` #040c15 | 9.72:1 | 4.5:1 text | pass |
| `accent` #5cc2ec | `accent-soft` #0e3148 | 6.69:1 | 4.5:1 text | pass |
| `accent-ink` #04121e | `accent` #5cc2ec | 9.35:1 | 4.5:1 text | pass |
| `accent-ink` #04121e | `accent-hover` #86d4f3 | 11.46:1 | 4.5:1 text | pass |
| `ok` #5ccb8f | `surface` #0c1c2b | 8.54:1 | 4.5:1 text | pass |
| `ok` #5ccb8f | `ok-soft` #123326 | 6.81:1 | 4.5:1 text | pass |
| `warn` #f0b257 | `surface` #0c1c2b | 9.21:1 | 4.5:1 text | pass |
| `warn` #f0b257 | `warn-soft` #3a2a10 | 7.38:1 | 4.5:1 text | pass |
| `danger` #f5847b | `surface` #0c1c2b | 6.96:1 | 4.5:1 text | pass |
| `danger` #f5847b | `danger-soft` #3e1b19 | 6.16:1 | 4.5:1 text | pass |
| `sun-ink` #ffe2a0 | `sun-soft` #38290a | 11.17:1 | 4.5:1 text | pass |
| `sun-ink` #ffe2a0 | `surface` #0c1c2b | 13.68:1 | 4.5:1 text | pass |
| `sun-on` #2a1c00 | `sun` #ffc848 | 10.76:1 | 4.5:1 text | pass |
| `coral` #ff8b7e | `surface` #0c1c2b | 7.60:1 | 4.5:1 text | pass |
| `coral` #ff8b7e | `surface-2` #122536 | 6.88:1 | 4.5:1 text | pass |
| `coral` #ff8b7e | `coral-soft` #3e1f1b | 6.53:1 | 4.5:1 text | pass |
| `coral` #ff8b7e | `sea-soft` #132c45 | 6.27:1 | 4.5:1 text | pass |
| `sea` #7fb4ff | `surface` #0c1c2b | 8.12:1 | 4.5:1 text | pass |
| `sea` #7fb4ff | `sea-soft` #132c45 | 6.70:1 | 4.5:1 text | pass |
| `mint` #4fd6b0 | `surface` #0c1c2b | 9.52:1 | 3.0:1 icon/UI | pass |
| `surface` #0c1c2b | `ink` #e4eef7 | 14.69:1 | 4.5:1 text | pass |
| `focus` #86d4f3 | `surface` #0c1c2b | 10.46:1 | 3.0:1 icon/UI | pass |
| `focus` #86d4f3 | `frame` #040c15 | 11.91:1 | 3.0:1 icon/UI | pass |
| `focus` #86d4f3 | `surface-2` #122536 | 9.47:1 | 3.0:1 icon/UI | pass |
| `mascot-body` #5b6e8a | `frame` #040c15 | 3.78:1 | 3.0:1 icon/UI | pass |
| `mascot-body` #5b6e8a | `surface` #0c1c2b | 3.32:1 | 3.0:1 icon/UI | pass |
| `mascot-beak` #ffbb55 | `mascot-body` #5b6e8a | 3.09:1 | 3.0:1 icon/UI | pass |
| `icon-dashboard` #4fd0df | `frame` / `surface-2` / `surface-3` / `surface` | 10.69 / 8.50 / 7.27 / 9.39 | 3.0:1 icon | pass |
| `icon-chat` #7fb4ff | same four | 9.24 / 7.35 / 6.28 / 8.12 | 3.0:1 icon | pass |
| `icon-schedule` #5ccb8f | same four | 9.73 / 7.74 / 6.61 / 8.54 | 3.0:1 icon | pass |
| `icon-exams` #f0a95a | same four | 9.85 / 7.84 / 6.70 / 8.65 | 3.0:1 icon | pass |
| `icon-library` #f08fbd | same four | 8.77 / 6.97 / 5.96 / 7.70 | 3.0:1 icon | pass |
| `icon-progress` #ff8b7e | same four | 8.65 / 6.88 / 5.88 / 7.60 | 3.0:1 icon | pass |
| `icon-shop` #ffc848 | same four | 12.73 / 10.13 / 8.66 / 11.18 | 3.0:1 icon | pass |
| `mascot-rim` #9fd9f2 | `scene-ice` #1a3047 | 8.78:1 | 3.0:1 | pass |
| `mascot-rim` #9fd9f2 | `scene-water` #0f3a5c | 7.69:1 | 3.0:1 | pass |
| `mascot-rim` #9fd9f2 | `scene-deep` #061a2c | 11.48:1 | 3.0:1 | pass |

Tone steps: `line`/`surface` 1.45, `surface-2`/`surface` 1.10, `frame`/`surface` 1.14,
`surface-3`/`surface-2` 1.17.

Rules that come with the numbers:

- `muted` is never used on `surface-3` (kept from the current rule).
- `sun` is a fill, never a lone glyph on white; the coin glyph uses a `sun-ink` stroke.
- Text never sits on a scene token. Scenes are behind nothing readable.
- In dark scenes the penguin always has the `mascot-rim` outline (body alone is 2.27:1 on night water).

## Where the scene lives: the "tank window" (as built, 2026-11-27)

The lead's answers (Q4–Q6) changed the first plan; this is what is built on
`lead/ui-aquarium-scene` (`frontend/src/components/aquarium/`).

- A decorative band at the **top of the page sheet**, above the page title, the full sheet width,
  inside the sheet's rounded corner (the sheet is the tank glass).
- **Fluid height for every screen**: `clamp(56px, 5cqi + 40px, 200px)`, where `cqi` is the
  sheet's width (the sheet is a size container). Measured by the visual loop: 56 px on a 360 px phone, 89 px at
  1280 px, 197 px on a 3440 px ultrawide. The sky and water span the whole sheet; the props and the
  penguin stay inside the content column (`max-w-6xl`), so on an ultrawide the scene does not drift
  away from the page.
- It **scrolls away with the page**, so it costs no space while working.
- It is inline SVG drawn from `--color-scene-*` tokens (no image files, no downloads), `aria-hidden`,
  `pointer-events: none`. The still frame is the reduced-motion, "calm" and screenshot version
  (lesson A9). At night an aurora ribbon (cyan, `scene-caustic`) crosses the sky.
- Content never overlaps the band, so the penguin can never cover content. The penguin actor is
  hidden under 768 px (the band itself shows on phones, still).
- Focus pages get a **quiet tank**: Take exam and the file reading view show only a still 24 px water
  line (no penguin, no motion).
- **Chat**: no band. The tunnel is a **transparent layer behind the conversation** (lead, Q5):
  water at 10–25 % opacity, the tunnel glass and light at 12–15 %. Text sits straight on it and
  keeps ≥ 4.5:1 (table below). Settings has an on/off switch "Aquarium behind the chat".
- **Settings → "Aquarium scenes: lively / calm / off"** (lesson A8, WCAG 2.2.2): lively = water
  light drifts and bubbles rise (3 rounds), the penguin plays its page-start act and greets once;
  calm = still frame plus the act; off = no band, no actor (the penguin on the Ask button stays as
  a still picture). Stored on the device until the account field from the schema branch exists
  (lead, Q6).

### Chat backdrop contrast (computed by `contrast.py`)

| Text | Backdrop (layer at opacity over `surface`) | Light | Dark |
|---|---|---|---|
| `ink` | `scene-water` at 0.20 | 14.76:1 | 13.78:1 |
| `muted` | `scene-water` at 0.20 | 6.07:1 | 6.81:1 |
| `accent` | `scene-water` at 0.20 | 6.15:1 | 8.00:1 |
| `ink` | `scene-deep` at 0.25 | 12.06:1 | 14.72:1 |
| `muted` | `scene-deep` at 0.25 | 4.96:1 | 7.28:1 |
| `accent` | `scene-deep` at 0.25 | 5.03:1 | 8.55:1 |
| `ink` | `scene-caustic` at 0.15 | 17.08:1 | 10.71:1 |
| `muted` | `scene-caustic` at 0.15 | 7.02:1 | 5.29:1 |
| `accent` | `scene-caustic` at 0.15 | 7.12:1 | 6.22:1 |

The limits: light `scene-deep` may not pass 0.25 (muted drops to 4.27:1 at 0.35); dark
`scene-caustic` may not pass 0.18 (muted 4.12:1 at 0.25).

## Per-page scenes

Each scene: day version (light) / night version (dark), what is in it, where the penguin starts
its page-start act (details in `penguin.md`).

| Page | Scene | Day (light) | Night (dark) | Reference |
|---|---|---|---|---|
| Dashboard | **The main viewing window**: an ice shelf on the left sloping into the water, a floating ice floe on the right, the water line across the band at 60 % height. | White ice, pale water, slow caustic light on the water. | Aurora ribbon in the sky (cyan-green), still water, a few slow bubbles. | B1 window, B6 aurora |
| Chat | **The acrylic tunnel**: a curved arch of glass, water all around, light from above in shafts. Only in the empty state (new conversation) at full height; once messages exist, a slim 32 px strip of tunnel arch. | Blue water, light shafts, bubbles rising. | Deep water, cyan caustics, darker arch. | B1 tunnels |
| Schedule | **Rock ledges**: terraced slate ledges stepping down to the water, one ledge per weekday; the sky tint follows the local hour (dawn, day, dusk) very lightly. | Grey-blue rock, snow on the ledge tops. | Ledges lit by small "keeper lamps"; today's ledge has a soft glow. | B4 cliffs, B3 ledges, B6 day-night light |
| Exams | **The diving board**: a carved-rock board over a deep pool, a ring of bubbles below. | Clear water, deep blue at the bottom. | Black-blue pool, the board edge lit. | B5 diving board, bubbles |
| Library | **The pebble beach**: a strip of grey pebbles at the water's edge with a pebble nest (files = pebbles). | Light grey pebbles, wet edge. | Pebbles with moonlit tops. | B2 gentoo pebble nests |
| Progress | **The deep tank with a depth gauge**: tick marks on the glass (0 m … 7 m); deeper = more study this week. | Gradient from ice-blue to deep blue. | Gradient from night water to abyss, ticks glow faintly. | B6 7 m tanks, B1 25 ft depth |
| Shop | **Morning snowfall over an iceberg**: an iceberg with a "changing corner" behind it; light snow falls when the page opens. | White snow, sky almost white. | Moonlit snow, aurora behind the iceberg. | B2 daily snow, B1 iceberg |
| Settings | **The keeper's door**: a calm wall with a round porthole window to the tank and a thermometer reading 9–11 °C. Almost still. | Frosted wall, a small blue porthole. | Dim wall, porthole glowing blue. | B8 behind the scenes, B6 temperature |
| Auth (sign in / up / password) | **The entrance**: the iceberg façade with a crevasse and a thin waterfall, mist at the base. Shown beside the form at ≥1024 px; a 120 px strip above the form at 768–1023 px; none on phones. | White iceberg, blue crevasse. | Blue-black iceberg, aurora above. | B1 exterior |
| Landing | **The big glass**: the iceberg above, the water line cutting the hero, the deep tank below; as you scroll the view "sinks" below the water line (scroll-linked, still under reduced motion). | Snow above, blue below. | Aurora above, bioluminescent cyan below. | B1, B6 |
| Onboarding | **The first swim**: a shallow pool edge; each step moves the penguin one step closer to the water, the last step it jumps in. | Shallow pale water. | Night pool. | Penguin chicks' first swim (Shedd press releases, not in the list) |
