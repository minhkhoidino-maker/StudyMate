# Cánh Cụt in the aquarium: behaviours and rules

Status: proposal. Extends IDEA-006 (Cánh Cụt everywhere). Built on the Duolingo/Rive lesson
(A11, A12): **a small state machine with a few parts that blend, not many one-off animations.**

## 1. Who is who: one actor, many pictures

- **The actor**: exactly one animated penguin per screen. It lives on the scene stage (the right
  45 % of the tank window band) at page start, then on its seat on the Ask button (laptops), or in
  the Ask panel header while the panel is open. Hidden under 768 px, as today.
- **Pictures**: every other penguin (chat avatars, MascotCard, empty states, reward card, shop
  item previews) is a **still** SVG that changes pose on an event (instant swap or 160 ms
  crossfade). No loops, no timers, no speech bubbles. This removes the two-penguins problem (F2).
- The actor and a picture never react to the same event at the same time; the picture wins inside
  its card, the actor only turns its head.

## 2. Hard rules (never broken)

1. **Never activates anything.** The actor has `pointer-events: none` everywhere, no click
   handlers, no focus, `aria-hidden="true"`. Its speech bubble is `aria-hidden` too; anything
   important it "says" must also be in the page text or a toast.
2. **Never blocks a click.** Its box (and bubble) has `pointer-events: none`; the Ask button below
   it keeps its own hit area. Tests check `document.elementFromPoint` at the button's centre.
3. **Never covers content.** It moves only inside the band (which content never overlaps) and on
   its seat/header (which pages keep free with `pb-20`). The speech bubble opens into empty
   space: in the band, to the left of the penguin but never past the band's 55 % line; on the seat,
   upward-left, max 192 px wide, and only when no toast, menu or dialog is open.
4. **Hidden under 768 px** (no band, no seat). Phones get the still pictures only.
5. **Off under reduced motion**: no movement at all; it stands in a still pose (the page's "end
   pose") and changes pose instantly on events. No speech bubbles appear on their own; a bubble
   only appears as a reaction and stays without motion for 2.6 s.
6. **Pauses when the tab is hidden** (`visibilitychange`): every loop, timer and act stops; on
   return it resumes from the idle pose, it does not replay the act.
7. **Freezes under layers 2–3**: any dialog, menu, toast or the Ask panel opening pauses it
   (except in the Ask panel header, where it becomes the panel's actor).
8. **User input wins**: pointerdown, keydown or scroll on content during an act jumps it to its end
   pose in ≤160 ms.
9. **Settings switch**: "Aquarium scenes: lively / calm / off" (WCAG 2.2.2, C8). Calm = act at
   page start and event reactions, no idle loop; off = no actor, no band.
10. **No sound** (IDEA-006 rule kept).

## 3. States (the state machine)

| State | Enters when | Looks like | Leaves to |
|---|---|---|---|
| `enter` | page settled (~340 ms after route change) | The page's act (§4), 1.2–2.4 s | `idle` (or `seat` if the band scrolls away) |
| `idle` | after an act | A small loop: blink every 3–6 s (random), weight shift, look around; a "fidget" (preen a wing, flap) every 12–20 s. **Stops after 3 fidgets** (≈1 min) and holds a calm pose until the next event. | `react`, `seat`, `sleep` |
| `seat` | band scrolled out of view, or 20 s of no events | Hops (penguin spring) from the band edge to the Ask button seat; sits. Idle continues on the seat at half rate. | `react`, `ask-header`, `enter` (new page) |
| `react` | an event (§5) | One reaction, ≤1.2 s, then back. Reactions queue: max 1 pending, newer replaces older. | previous state |
| `think` | chat waiting for the AI | Telescope (searching files), pencil (writing), magnifier (tool running); one 1.2 s sway beat; crossfade between props on step change. | `react` (happy) when the first token arrives |
| `ask-header` | Ask panel opens | Hops from the seat into the panel header and sits; in the side chat it becomes the `think` actor. | `seat` on close |
| `sleep` | Focus timer running, or night theme + 2 min idle | Eyes closed, slow breathing scale 1 ↔ 1.01 at 4 s (or still in calm). | `react` (wakes on any event) |
| `still` | reduced motion or scenes off | End pose of the page, no motion. | instant pose swaps |

## 4. Page-start act (interacting with the background)

Once per navigation. Short version (one beat, ≤0.8 s) if the same page was visited in the last 5
minutes, so it does not get tiring. Keyboard navigation and reduced motion skip it (end pose).

| Page | Act (1.2–2.4 s) | End pose |
|---|---|---|
| Dashboard | Slides belly-first down the ice shelf (tobogganing), plops into the water (a ring of ripples, 6 bubbles), pops up beside the ice floe and climbs on. | Standing on the floe, facing the content. |
| Chat (empty state) | Swims through the tunnel from right to left, leaving a bubble trail; turns and waves at the glass. | Floating at the tunnel window. Once messages exist: no act, it goes to `think` / `idle` in the slim strip. |
| Schedule | Hops ledge to ledge (one per weekday) and stops on today's ledge; points at the "now" line with a wing, holding a small clock (IDEA-006 Phase 2). | On today's ledge with the clock. |
| Exams | Walks to the end of the rock diving board, bounces twice, dives; surfaces with a splash ring. On Take exam: the dive happens once, then quiet tank. | Treading water below the board. |
| Library | Waddles along the pebble beach, picks up a pebble, drops it on the nest pile. | Beside the nest. |
| Progress | Dives down the depth gauge to this week's depth (deeper = more study minutes), with a trail of bubbles; taps the gauge mark. | Hovering at the mark. |
| Shop | Snow starts falling; it catches a flake on its beak, then hops behind the iceberg and back out wearing the equipped outfit. | Beside the iceberg. |
| Settings | Peeks through the porthole of the keeper's door, waves once. | Gone (Settings is calm; no idle on this page). |
| Sign in / up | Waves from the top of the entrance iceberg (≥1024 px). | Standing on the iceberg. |
| Landing | Stands at the water line; as the hero scrolls, it dives through the line (scroll-linked). | Under water, swimming slowly (stops after 3 loops). |
| Onboarding | Each step: one step closer to the pool edge; last step: jumps in. | In the pool. |

Night theme: same acts, but slower (×1.2) and with the moonlight rim; in idle it may fall asleep
(`sleep`) after 2 minutes.

## 5. Reactions to assets (events)

| Event | Reaction (≤1.2 s) | Where |
|---|---|---|
| Primary action succeeded (plan created, task added, exam created) | Claps wings twice, mood `cheer`. | Band or seat. |
| Task / session marked done | Hop + `cheer`; on the schedule, hops to the next ledge. | Band or seat. |
| Validation error near the band | Head tilt, mood `think`. Max once per field. | Band. |
| Request error | Mood `sad`, wing on chest. | Seat. |
| Coins change | Turns its head toward the coin badge, mood `wow`. | Seat. |
| Notification bell swings | Looks up at the bell. | Seat. |
| Chat message sent | Watches the bubble rise. | Ask header / chat strip. |
| AI thinking / tool running | `think` state with the matching prop. | Chat strip / Ask header. |
| Exam result | Cheer (≥ pass mark) or comfort (below), once. | Band (results page). |
| Toast success | Small hop on its seat. | Seat. |
| Hold-to-delete held | Covers its eyes with a wing. | Seat. |
| Drag-to-ask (PR #50) | Holds a fishing rod while you drag; reels in on release. | Seat. |
| Theme switch | Yawns (to night) or stretches (to day). | Band or seat. |
| User idle 2 min (night) | Falls asleep. | Band or seat. |
| Greeting line | At most **one** speech line per page visit, 8 s after the act, only if nothing else is happening; random line from i18n; shows 2.6 s. Replaces today's 10 s timer. | Seat (bubble up-left). |

## 6. Performance limits

- **Only `transform` and `opacity`** on the penguin and scene layers. No `filter`, no
  `box-shadow`, no layout properties. SVG parts animate with CSS transforms on `<g>` elements
  (`transform-box: view-box`, as `mascot-wing` does today).
- **CSS keyframes / WAAPI for predetermined acts** (they stay smooth while the page loads; Emil
  "CSS beats JS under load"). Motion springs only for interruptible moves (hops, seat handoff).
- **One actor**, at most **12 animated nodes** at once in the band (penguin parts + ≤6 bubbles or
  snowflakes). Bubbles and snow are reused pools, not created per frame.
- Ambient loops are long and cheap (caustic drift 12–20 s linear on one layer); they **stop after
  3 loops** and when the band is off screen (IntersectionObserver).
- **Not on phones** (<768 px): no actor, no ambient. Calm level also when `saveData` is on.
- No `requestAnimationFrame` loop running while idle; timers are cleared on unmount and on hidden
  tab.
- Budget: the band and penguin add **< 15 KB** gzipped (inline SVG + CSS), no images, no new
  library (Motion is already in the stack; IDEA-006 decision of 2026-11-23 kept).
- Check: no frame over 16 ms in a Chromium performance trace of each page-start act at 1280 px
  with 4× CPU throttling (`test-loop.md`).

## 7. Drawing needs (for whoever draws)

New props on the existing flat SVG (same style as the telescope): clock, pencil, magnifier, book,
pebble, fishing rod. New poses: toboggan (belly-down), swim (horizontal), dive (head-down),
sit-on-ledge, sleep. Each pose reuses the body, belly, wings and face parts; only transforms and
which parts show change.
