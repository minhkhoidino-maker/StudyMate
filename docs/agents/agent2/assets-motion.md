# Assets and motion

Status: proposal. Every asset in the app, how it moves, how it hands off to its neighbours, what
it does under reduced motion, and what the penguin does near it. Built on `emil-design-eng`
(frequency → purpose → easing → duration) and `ui-ux-pro-max` §7 (animate 1–2 key elements per
view, exits ~60–70 % of entries, stagger 30–50 ms, interruptible, never block input).

## 1. What is broken today (found in the code)

| # | Where | Problem | Fix in this spec |
|---|---|---|---|
| F1 | `Button.tsx` + `index.css` | `.pressable` (scale 0.97) and `.chunky` (translateY 2px) both set `transform` on `:active`; `.chunky` comes later in the file, so the scale never runs. `box-shadow` is not in the transition list, so the key edge snaps while the button glides. | One press recipe per button type (§3, Buttons). Edge and travel share one transition. |
| F2 | Dashboard | Two endless loops with different beats on one screen: MascotCard `bob` (2.4 s) and the Ask penguin `sway` (3.2 s). Both penguins greet on their own 10 s timers, so two penguins talk. | **One actor penguin per screen** (`penguin.md`). Card penguins and avatars are still pictures that react only to events. |
| F3 | `Mascot.tsx` | Greeting timers and loops keep running in a hidden tab; nothing can pause them (WCAG 2.2.2, C8). | Pause on `visibilitychange`; Settings switch; idle stops itself after 3 loops. |
| F4 | `.pop-in` (RewardCard) | Starts at `scale(0.6)` and overshoots to 1.08; the house rule says start at ≥0.95, and it clashes with every other ease-out entry. | Reward = scale 0.96 → 1 with a spring (bounce 0.25), coins count up (§3, Exams). |
| F5 | `.mascot-bubble` | Opacity 180 ms and transform 260 ms, so the bubble arrives in two parts; it leaves with the same timing as it came. | One duration for both properties; exit 70 %. |
| F6 | Ask panel (AppShell) | Enter and exit both 260 ms; no backdrop; the penguin on the button keeps swaying under the open panel. | Exit 170 ms; penguin hops into the panel header (handoff, §3). |
| F7 | `Dialog.tsx` | Overlay 180 ms and panel 260 ms on enter and exit; exit not faster. | Overlay and panel share 240 ms in, 170 ms out. |
| F8 | Chat "thinking" | Three dots on a 1 s loop next to the telescope on a 2.4 s loop: two rhythms side by side. | One beat (1.2 s) shared by the penguin and the status line; dots removed (§3, Chat). |
| F9 | Route change | Pages snap with no transition while panels slide: inconsistent. | Page enter/exit choreography (§2). |
| F10 | `ShopPage` progress bar | Animates `width` (layout). | `transform: scaleX()` from the left. |
| F11 | Library upload bar | `slide` keyframe has no reduced-motion rule. | Reduced: a still 40 % bar with a pulsing opacity (0.6 ↔ 1, 1.2 s) or plain text "Uploading…". |
| F12 | Colours | MascotCard uses `sea-soft` blue and `sea` links inside a teal UI ("conflicting colours"); `coral` text is 3.04:1, `sea` link on `sea-soft` 3.40:1. | New palette (`palette.md`): one cold family, warm only on the penguin and rewards; all text ≥4.5:1. |
| F13 | ChatThread | Raw durations (`duration-150`) instead of tokens. | Only tokens (§2). |

## 2. The system: tokens, layers, one conductor

### Motion tokens (proposed; names in `rule-changes.md` R3)

| Token | Value | Use |
|---|---|---|
| `--dur-press` | 120 ms | Press down / release. |
| `--dur-fast` | 160 ms | Hover, chips, tooltips, menus, small reveals. |
| `--dur-panel` | 240 ms | Dialogs, drawers, the Ask panel, sheets. |
| `--dur-exit` (new) | 170 ms | Every exit of a panel or dialog (≈70 % of entry). Small things exit in 120 ms. |
| `--dur-page` (new) | 200 ms | Page content entry. |
| `--stagger` (new) | 40 ms | Between list items; at most 6 items staggered (≤200 ms extra), the rest arrive with the 6th. |
| `--dur-celebrate` (new) | 600 ms | Rare moments: exam passed, streak bonus, plan created. Never more than one per minute. |
| `--dur-scene` (new) | 1.2–2.4 s | **Scene and penguin only** (decorative layer, never in the way). |
| Penguin spring | `{ type: 'spring', duration: 0.5, bounce: 0.2 }` | Hops, landings, pop-ups (C6, A10). |
| UI spring | `{ type: 'spring', duration: 0.3, bounce: 0 }` | Layout moves: reorder, tab pill, calendar block settle. |
| Easing | `--ease-out` entries; `--ease-drawer` panels; `--ease-in-out` on-screen moves; linear only for progress and spinners. Never ease-in. | |

### Three motion levels

| Level | When | What runs |
|---|---|---|
| Full | Default with `prefers-reduced-motion: no-preference` and scenes "lively". | Everything below. |
| Calm | Settings "calm", or a phone (<768 px), or `navigator.connection.saveData`. | UI motion as normal; scenes are still frames; penguin does only its page-start act and event reactions, no idle loop. |
| Reduced | `prefers-reduced-motion: reduce`, or Settings scenes "off". | No movement (no translate, scale, rotate). **Fades stay**, 120 ms opacity only (lesson C11: opacity is safe). Scenes still, penguin still (a pose change is an instant swap). Spinners become a static icon plus text. |

(Today `tokens.css` sets every duration to 0 under reduced motion; this keeps short fades so
changes are not jarring. See `rule-changes.md` R4.)

### Layers and who may move

| Layer | Contents | Rule |
|---|---|---|
| 0 Scene | Tank window band, water line, caustics, snow, bubbles, the penguin while in the band | Slowest. Pauses when anything on layers 2–3 opens. |
| 1 Content | Page sheet, cards, lists, forms | Moves only on page entry, data arrival and direct interaction. |
| 2 Floating | Ask button + seated penguin, toasts, menus, popovers, tooltips, Focus timer | Enters from its anchor; never moves content. |
| 3 Modal | Dialogs, Ask panel, sheets | While open, layers 0–1 freeze their decorative motion. |

**One loud thing at a time:** a celebration, a dialog or a toast holds the "stage"; the penguin's
idle and the scene ambient pause until it ends. **User input wins:** any pointerdown, keydown or
scroll on content jumps decorative motion to its end state in ≤160 ms (C6, `interruptible`).

### Page transition (the chain every page follows)

| t | What happens |
|---|---|
| 0 ms | Route changes. Old content: opacity 1 → 0, 100 ms, no movement (exits are quick). Scene band: crossfade to the new page's still frame, 240 ms. |
| 100 ms | New content: opacity 0 → 1 + translateY 6 px → 0, `--dur-page` 200 ms `--ease-out`. Top-level blocks stagger 40 ms (max 6). |
| ~340 ms | Page is settled. Scene ambient starts. The penguin's page-start act starts (`penguin.md`), only if the band is on screen and the tab is visible. |
| any time | User input → everything jumps to the end. Keyboard route changes (shortcuts) skip the stagger and the penguin act (A4). |

Back/forward navigation: same, no direction slide (sidebar navigation is not a stack, so a slide
would lie about direction).

## 3. Every asset

Format: **Trigger** · **What moves** · **Duration / easing** · **Chains with** · **Reduced motion** ·
**Penguin nearby**. [PR] = lives in a file of an open PR (#50 or #53); its redesign waits until that
PR merges (list in §4).

### Shell

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Sidebar nav item [PR] | hover / press / route active | Hover: background tone fades in. Active: the grey pill **slides** from the old item to the new one (shared layout). Icon nudges 1 px up on hover. | Hover 160 ms ease-out; pill UI spring 0.3 s; press 120 ms | The pill lands as the page content starts its entry (both ~200 ms), so they feel like one move. | Pill jumps; tone fade 120 ms. | None (the penguin never enters the sidebar). |
| Sidebar fold / unfold [PR] | button click | Sidebar width change is **not animated** (layout); labels fade 120 ms; icons stay put. | 120 ms fade | Sheet re-flows once. | Same. | None. |
| Folded-sidebar tooltip [PR] | hover / focus | Fade + 4 px slide from the icon side; instant on the next item (Emil tooltip rule). | 160 ms in, 120 ms out; 300 ms hover delay, 0 for the next | — | Fade only. | None. |
| Phone bottom tab bar [PR] | tap | Active pill fades and scales 0.96 → 1 behind the icon; icon stroke thickens. | 160 ms ease-out | Page entry follows. | Fade only. | None (hidden under 768 px). |
| Top bar search [PR] | focus | Field background deepens one step, focus ring. Results page entry as normal. | 160 ms | — | Same. | Peeks once per session from the band edge with a magnifier when the user first focuses search (only if the band is visible). |
| Coin badge [PR] | coins change | Number rolls (old digits slide up and fade, new slide in); a coin glint passes once. | 400 ms total (digits 240 ms, glint 160 ms after) | Follows the reward card's coin count-up; the badge rolls **after** the card finishes. | Number swaps with a 120 ms fade. | Turns its head toward the badge (event reaction). |
| Notification bell + menu | click / new notification | Menu: scale 0.95 → 1 + fade from the bell (origin top right). New item: bell swings ±8° twice. | Menu 160 ms in / 120 ms out; swing 400 ms ease-in-out, max once a minute | Opening the menu pauses the scene. | Menu fades; no swing (a dot appears). | Looks up at the bell when it swings. |
| Page sheet / route | route change | See §2 page transition. | 100 + 200 ms | Starts the penguin act. | 120 ms crossfade. | Page-start act. |
| Tank window band (new) | page load | Still frame crossfades in; ambient (caustic drift, bubbles, snow) starts after settle. | Crossfade 240 ms; ambient loops 8–20 s, `linear` drift | §2. | Still frame only. | Its stage. |
| Floating Ask button [PR] | hover / press / open | Hover: lifts 1 px, shadow grows. Press: down 2 px. Open: the button scales 0.96 and fades as the panel slides in from the same corner. | 160 / 120 / 240 ms | Hands off to the Ask panel. | Fade. | Seated on top. On open it hops into the panel header (§ Ask panel). |
| Drag-to-ask cable [PR] (PR #50, new) | press and drag | A line from the cable button to the pointer; the target block gets an outline. | Follows the pointer 1:1 (no easing while dragging); release: line retracts to the button 170 ms ease-out | Opens the Ask panel with the captured text. | Line appears/disappears instantly. | Proposal: the line becomes the penguin's **fishing line**; it sits on the button holding the rod while you drag, and "reels in" on release. Colours must move to tokens (it uses raw `#3b82f6` / `bg-white` today). |
| Focus timer card | start / tick / end | Card slides up 24 px + fade; the ring progress uses `stroke-dashoffset` linear; end: one soft pulse. | 240 ms in, 170 ms out; ring linear | Starting it turns the band into "quiet tank". | Fade; ring still moves (it is information, not decoration) but steps every 10 s. | Penguin goes to sleep on the ledge (eyes closed, no loop) while the timer runs. |

### Controls

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Primary button ("chunky") | hover / press / loading / success | Hover: fill one step deeper. Press: travels down 2 px **and** the edge shrinks 3 → 1 px in one transition (fixes F1). Loading: label crossfades to a spinner + "…ing" label (blur 2 px masks the swap). Success: label crossfades to a check for 800 ms, then back. | Hover 160; press 120 ease-out; release 160; label swap 160 | A success that creates something (plan, exam) hands off to that item's entry. | No travel (edge change only); label swaps fade 120 ms. | Claps once (event) when a primary action succeeds, if visible. |
| Secondary button | same | Same recipe on `surface-2` with a `surface-3` edge. | same | — | same | — |
| Ghost / icon button | hover / press | Background tone; press scale 0.96. | 160 / 120 | — | Tone only. | — |
| Danger button | hover / press / confirm | Tone; destructive confirm uses **hold-to-confirm** only for "delete all" actions: a fill sweeps left → right. | Hold 1.2 s linear; release snaps back 170 ms ease-out | Opens the result toast. | Becomes a normal click + confirm dialog. | Covers its eyes with a wing while held. |
| Text input / textarea | focus / error / valid | Background deepens, focus ring appears; error: field border turns `danger`, message fades in below (no shake: shaking moves content and is bad for vestibular users). | 160 ms | Error message appears with the field, not at the top. | Same (no movement anyway). | Tilts head ("think" mood) on a validation error near it, never more than once per field. |
| Select / menu / dropdown | open / choose | Scale 0.96 → 1 + fade from the trigger (origin = trigger); item highlight moves with the pointer, no animation on arrow keys. | 160 in / 120 out | Choosing closes it, then the value crossfades in the field. | Fade. | — |
| Checkbox / toggle | click | Check mark draws (`stroke-dashoffset`); toggle knob slides with UI spring; track colour fades. | 160 ms; knob spring 0.3 s | — | Instant state, 120 ms colour fade. | — |
| Date / time inputs | open picker | Same as menu. | same | — | same | — |
| Tabs (Settings, Library, Exams, side-chat "lesson" tab) | click | Underline/pill slides between tabs (shared layout); panel content crossfades (no slide). Arrow keys: instant. | Pill UI spring 0.3 s; content 160 ms | — | Pill jumps; content fades 120 ms. | — |
| Chips / filters | toggle | Fill fades in, check icon slides in 4 px from the left. | 160 ms | List below re-filters with a 120 ms crossfade, no reflow animation. | Fade. | — |
| Tooltips | hover 300 ms / focus | Fade + scale 0.97 → 1 from the trigger; next one instant. | 160 / 120 | — | Fade. | — |
| Links | hover | Underline slides in from the left (`scaleX`). | 160 ms | — | Underline appears. | — |

### Containers and feedback

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Cards (dashboard widgets, exam cards, file cards) | page entry / hover / press (if clickable) | Entry in the page stagger; hover: background one tone up (no lift, no shadow: resting things have no shadow); press scale 0.98. | Entry 200; hover 160; press 120 | — | Fade entry. | Can perch on a card's top edge **only inside the band**, never on the sheet. |
| Dialog (`ui/Dialog`) | open / close | Overlay fades; panel scale 0.96 → 1 + fade, centred (modals are not origin-aware). Focus moves in after the panel is visible (no wait: focus at once, motion continues). | 240 in / 170 out, `--ease-drawer` | Scene and penguin freeze while open; resume 200 ms after close. | Fade 120 ms. | Freezes; resumes after. |
| Toasts | an action finishes | Slide up 100 % of own height + fade from the bottom-right (above the Ask button); stack, expand on hover; swipe right to dismiss; timer pauses on hover and hidden tab (A2). | 240 in / 170 out | Replaces the penguin bubble for that moment (never both). | Fade. | If the toast is a success, the penguin gives a small hop on its seat. |
| Empty state | no data | Illustration fades in; the action button arrives with the last stagger step. | 200 ms | — | Fade. | The empty state picture is a **still** penguin with a hint (IDEA-006 Phase 2), not the actor. |
| Loading (skeleton / spinner) | fetching | Skeleton: a 1.2 s linear shimmer (opacity 0.6 ↔ 1, not a moving gradient). Spinner only for actions, not pages. Show nothing for the first 300 ms (no flash). | 1.2 s linear | Skeleton crossfades to content 160 ms. | Static skeleton at 0.8 opacity. | Holds the telescope only in chat; elsewhere stays seated. |
| Error state | request fails | Fades in; "Try again" button focused. No shake. | 160 ms | — | Fade. | Mood "sad" (comforting), still. |
| Progress bars (upload, shop goal, unit progress) | value changes | `scaleX` from the left with UI spring; indeterminate: a 40 % block slides linear 1.2 s. | spring 0.3 s / 1.2 s linear | — | Jumps; indeterminate = pulsing opacity. | — |

### Chat (ChatPage, ChatThread [PR], Ask panel [PR])

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| User bubble [PR] | send | Rises from the composer: translateY 8 px + fade, origin bottom right. | 200 ms ease-out | Starts the "thinking" state 0 ms after it lands. | Fade. | Watches the bubble go up (head turn). |
| Assistant bubble [PR] | first token | Avatar + name fade in, then text streams (below). | 200 ms | Replaces the thinking row with a crossfade (same height, no jump). | Fade. | The avatar penguin switches to "happy". |
| Streaming text [PR] | tokens arrive | New words fade in from 0 → 1 over 120 ms per chunk (no per-letter typing effect, no cursor blink). Scroll follows only if the user is at the bottom. | 120 ms per chunk | Sources and action cards wait until the stream ends, then stagger in. | Text appears without fade. | — |
| Composer [PR] | focus / type / send | Focus: border and ring; typing: **no animation** (A4); send button morphs arrow → stop square while streaming (A5). Textarea grows by height without animation (layout). | Morph 160 ms | Send → user bubble. | Instant morph. | When the composer is empty for 20 s on the chat empty state, the penguin taps the glass once (band only). |
| Thinking / tool running (Agent 1 placeholder) [PR] | waiting for the AI / a tool runs | One row: the penguin (telescope = searching files; pencil = writing; magnifier = tool running) + a status line that **crossfades** between steps ("Searching your files…" → "Writing…"). One 1.2 s beat for the penguin's sway; no dots (fixes F8). | Step crossfade 160 ms; beat 1.2 s ease-in-out | Collapses into the assistant bubble when the first token arrives. | Still penguin per step; text swaps. | This **is** the penguin's thinking state (`penguin.md`). |
| Source chips [PR] | stream ends | Stagger in 40 ms each (max 6), fade + 4 px rise. Hover: tone; click opens the file viewer. | 160 ms each | After the stream. | Fade. | — |
| Action card (existing + Agent 1 states) [PR] | AI proposes a change | Card enters after sources (fade + 6 px). Confirm: the button shows loading → the **card morphs** to its confirmed state (title stays, body crossfades to "Done: …" with a check that draws). Cancel: card collapses to a one-line "Cancelled" (height via `grid-template-rows`, 200 ms). | 200 / 160 / 200 | Confirmed → toast + the changed page item gets a highlight when visited. | Fades and instant height. | Thumbs-up wing on confirm. |
| Term highlight (Agent 1 placeholder) | term appears in an answer | Static highlight (underline in `accent`); on hover/focus a definition popover scales from the term. | Popover 160 / 120 | — | Fade. | — |
| Unit progress (Agent 1 placeholder) | lesson step completes | Segmented bar: the next segment fills with `scaleX` spring; the label number rolls. | spring 0.3 s | Followed by the unit quiz card entry. | Jump. | Hops forward one step on the band. |
| Unit quiz (Agent 1 placeholder) | quiz card shows / answer chosen | Options stagger in; choosing: chosen option tone → result colour + icon; correct: a small check pop (scale 0.96 → 1). Wrong: no shake; the right answer gets a calm outline. | 160 ms; stagger 40 | Next question crossfades in place. | Fades. | Cheers (correct) / comforts (wrong), as the exams. |
| Side-chat "lesson" tab (Agent 1 placeholder) [PR] | switch tab in the Ask panel | Tab pill slides; panel content crossfades. | spring 0.3 s / 160 ms | — | Fade. | — |
| Ask panel (side chat) [PR] | open / close | Laptop: slides in from the right 24 px + fade (`--ease-drawer`). Phone: bottom sheet that follows the finger, snap at 60 % and 100 %, flick to dismiss (A3). Backdrop fades on phones only. | 240 in / 170 out | The seated penguin hops from the Ask button into the panel header and sits there; on close it hops back. | Fade 120 ms; penguin teleports. | Header seat while open (it is the only actor then). |
| Chat empty state [PR] | new conversation | Tunnel scene full height; suggestion chips stagger. | 200 ms + stagger | — | Still scene. | Swims through the tunnel once, then waves. |

### Schedule

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Calendar view switch (day/week/month) | click | Grid crossfades; no slide. | 160 ms | — | Fade. | — |
| Calendar blocks (sessions, tasks) | load / drag / drop / mark done | Load: in the page stagger (by day column, 40 ms). Drag: block lifts (shadow, scale 1.02) and follows the pointer 1:1; drop: settles with UI spring into the slot. Done: a check draws, block tone softens; a small burst of 6 ice crystals (transform/opacity) once. | Lift 120; settle spring 0.3 s; burst 600 ms | Done → progress ring on the dashboard updates next visit. | Instant move; no burst (check only). | Hops to today's ledge; claps on "done". |
| "Now" line | every minute | Moves by `transform` once a minute (no continuous motion). | 400 ms ease-in-out | — | Jumps. | Points at it during the page-start act. |
| Free-time editor rows | add / remove | Row enters with height (`grid-template-rows`) + fade; remove collapses. | 200 / 170 | — | Instant. | — |
| Tasks panel list | add / complete / reorder | Add: slides in 8 px + fade at the top; complete: strike-through draws left → right, row fades to muted; reorder: UI spring layout. | 200 / 240 / spring | Completing the last task of the day → "day clear" celebration (rare). | Fades. | Holds a clock during page start (IDEA-006). |
| Plan preview card (SCH, chat) | plan generated | Sessions stagger onto the mini calendar (40 ms, max 6). | 200 + stagger | Confirm → calendar blocks enter on the schedule page. | Fade. | — |

### Exams

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Exam list cards | page entry | Stagger. | 200 + 40 | — | Fade. | Stands on the diving board. |
| Exam form (dialog) | open | Dialog recipe. | 240 / 170 | Create → loading on the button → navigate to the exam. | Fade. | — |
| Take exam page (quiet tank) | start | Question card fades in; timer chip appears. No scene motion. | 200 | — | Fade. | Dives once at "Start" (in the band, before quiet mode), then quiet. |
| Question navigation | next / previous / jump | Question content crossfades in place (keyboard: instant). The question map dot fills. | 160 ms | — | Fade. | — |
| Answer inputs (MC, TF, fill-in, short answer) | choose / type | Option tone + radio dot scales in (0.6 → 1 is allowed **inside** a 16 px dot; it is a mark, not an element entry). Typing: none. | 120 ms | — | Instant. | — |
| Timer | ticking / 5 min left | Digits change without animation; at 5 min the chip turns `warn` with one 160 ms tone fade; no blinking. | 160 | — | Same. | — |
| Submit / grading | submit | Button loading; then the result page. | — | Result page entry. | — | Holds a pencil while grading (IDEA-006). |
| Result summary + reward card | result loads | Score number counts up (600 ms ease-out); reward card scale 0.96 → 1 spring (bounce 0.25); coins count up; then the coin badge rolls (fixes F4). | `--dur-celebrate` | Reward → coin badge → streak line, in that order, each after the previous ends. | Numbers appear; card fades. | Cheers (pass) or comforts (low score), once. |
| Answer feedback / rubric / "why" | expand | Height via `grid-template-rows` + content fade; chevron rotates. | 200 / 160 | — | Instant. | — |
| Report dialog, dispute card | open | Dialog recipe / card entry. | 240 / 170 | — | Fade. | — |
| Flashcards | flip / next | 3D flip `rotateY` 180° (`preserve-3d`); next card slides out left, new in from right (spatial: a deck). Keyboard: instant flip. | Flip 300 ms ease-in-out; next 200 ms | — | Crossfade front/back. | — |

### Library [PR] (LibraryPage is in PR #53; FileViewer is free)

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Upload drop zone [PR] | drag over | Zone tone deepens, dashed border animates its dash offset slowly (1 s linear) while a file hovers. | 160 + loop while hovering | Drop → upload row. | Tone only. | Waddles to the beach edge with open wings ("catch"). |
| Upload / processing row [PR] | upload | Row enters; progress `scaleX`; processing: indeterminate bar; done: check draws, row tone flashes `ok-soft` once. | 200 / spring / 1.2 s / 600 | — | See F11. | Reads a book while a file is processed (IDEA-006); carries a pebble to the nest when done. |
| File list / folders [PR] | page entry, open folder | Stagger; folder open: list crossfades. | 200 + 40 / 160 | — | Fade. | — |
| File viewer (page reading) | open / page change | Viewer enters as a page; page turns crossfade; the cited chunk highlight fades in and scrolls into view smoothly (instant under reduced). | 200 / 160 | From a source chip: the chip's page number is shown on the highlight. | Instant scroll; fade. | Quiet tank (no penguin) while reading. |
| Search results (top bar) | query | List crossfade. | 160 | — | Fade. | — |

### Progress, dashboard, shop, settings, auth, onboarding

| Asset | Trigger | What moves | Duration / easing | Chains with | Reduced | Penguin |
|---|---|---|---|---|---|---|
| Charts (Progress) | data loads | Bars grow with `scaleY` from the baseline, staggered 30 ms per bar (max 7); lines draw with `stroke-dashoffset` 600 ms; planned (`surface-3`) first, actual (`accent`) after. Tooltips: tooltip recipe. | 600 ms total | — | Static chart. | Dives to the week's depth on the depth gauge. |
| Readiness / streak widgets | load / change | Ring fills (dashoffset) 600 ms; number counts up. | 600 | — | Static. | — |
| Diagrams (Mermaid, formulas in chat) | render | Fade in only. | 160 | — | Instant. | — |
| Dashboard MascotCard | load / coins change | Still penguin in the outfit (no `bob`); reacts with a pose when coins change. | Pose swap 160 | — | Instant pose. | Not the actor (the band penguin is). |
| Shop items | hover / buy | Hover: item preview penguin tries the item on (pose swap); buy: button success → coins roll down → item card "Owned" crossfade; snow burst in the band. | 160 / 600 | Buy → coin badge roll → wardrobe update. | Fades. | Actor penguin changes behind the iceberg and comes out wearing it. |
| Shop goal bar | value | `scaleX` spring (fixes F10). | spring 0.3 s | — | Jump. | — |
| Settings rows [PR] | toggle / save | Toggle recipe; "Saved" inline text fades for 1.5 s. | 160 | — | Fade. | Peeks through the porthole once per visit. |
| Theme switch [PR] | light ↔ dark | Whole UI crossfades colours 240 ms (`transition: background-color, color` on the root only during the switch); the scene switches day ↔ night with the aurora fading in. | 240 ms | — | Instant. | Yawns (night) or stretches (day). |
| Sign in / sign up / password [PR] | load / submit / error | Form fades in; the entrance scene fades in beside it; submit loading; error message fades in under the field. | 200 / 160 | Success → app shell page entry. | Fades. | Waves once from the iceberg (≥1024 px only). |
| Landing | scroll | Sections reveal with fade + 12 px rise once (IntersectionObserver); hero scene "sinks" below the water line with scroll (scroll-linked transform, ≤40 px parallax). | 400 ms reveals (landing is a page, not an app screen) | — | No scroll link, no reveals: everything visible. | Dives through the water line as the hero scrolls. |
| Onboarding steps | next / back | Step content slides 24 px in the direction of travel + fade (it is a real sequence). | 220 / 170 | — | Fade. | Moves one step closer to the pool each step; jumps in at the end. |

## 4. Assets in files of open PRs (redesign waits)

Checked with `git diff --name-only main...origin/<branch>` on 2026-11-27.

| PR | Branch | Frontend files | Assets that wait |
|---|---|---|---|
| #50 | `m5/account-security-drag-to-ask` | `app/App.tsx`, `app/AppShell.tsx`, `pages/auth/PasswordPages.tsx`, `pages/auth/SignInPage.tsx`, `pages/chat/ChatThread.tsx`, `pages/settings/SettingsPage.tsx`, `api/hooks/settings.ts`, `api/schema.d.ts`, `i18n/en.json`, `i18n/vi.json` | Sidebar, folded tooltips, phone tab bar, top bar (search, coin badge slot, sign-out), page sheet, floating Ask button and seated penguin, **drag-to-ask cable (new)**, Ask panel and side chat, routes; chat bubbles, composer, streaming, thinking, telescope, chat empty state, action cards inside the thread; sign-in and password pages; settings page (theme switch, rows). The tank window band must be mounted in AppShell, so **the shell work waits for #50**. |
| #53 | `m2/lib-04-no-translate` | `pages/library/LibraryPage.tsx`, `i18n/en.json`, `i18n/vi.json` | Library page: drop zone, upload rows, file list, folders. |
| #52 | `m5/schema-account-security` | `api/schema.d.ts` only | None visual. |
| #54 | `ha/eval-test-cases` | none | None. |

Also: any new i18n keys (scene settings, penguin lines) touch `en.json` / `vi.json`, which #50 and
#53 both change, so i18n additions should land after both merge.
