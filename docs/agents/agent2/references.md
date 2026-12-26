# References for the penguin-aquarium redesign (for the lead to approve)

Status: **waiting for the lead's approval. Nothing is built from these yet.**

How these were checked (2026-11-27): every URL below was opened with a web fetch in this session.
"Read" means the page text loaded and the takeaway is based on it. "Title only" means the page
exists (its title loaded) but its body is drawn by JavaScript, so the takeaway is from what that
guide is known for, and the lead should open it in a browser to confirm. No images or files were
downloaded. Takeaways are in my own words.

Count: 33 pages opened; 30 read, 3 title only.

## (a) Products known for small, detailed micro-interactions (12)

| # | Product | URL | Checked | What to learn from it |
|---|---|---|---|---|
| A1 | Linear | https://linear.app/ | Read | Speed is the design: states change at once, motion is short and quiet, nothing waits for an animation. Our standard for app screens (dashboard, schedule, settings). |
| A2 | Sonner (toasts, by Emil Kowalski) | https://sonner.emilkowal.ski/ | Read | Toasts stack, expand on hover and swipe away in the direction they came from. Model for our toasts: same entry and exit edge, timers pause when the tab is hidden. |
| A3 | Vaul (drawer, by Emil Kowalski) | https://vaul.emilkowal.ski/ | Read | A drawer that follows the finger and settles with the iOS drawer curve. Model for the Ask StudyMate panel on phones (bottom sheet) and the `--ease-drawer` token we already have. |
| A4 | Raycast | https://www.raycast.com/ | Read | Keyboard actions have no open/close animation. Rule for us: anything opened by a shortcut or arrow keys appears instantly; only pointer-opened things animate. |
| A5 | Family (wallet app) | https://family.co/ | Read | "Seamless animations between states": one element morphs into the next instead of swapping. Model for the chat action card (proposal → confirmed → done) and the composer (idle → sending → streaming). |
| A6 | Devouring Details (Rauno Freiberg) | https://devouringdetails.com/ | Read | An interactive manual of interaction details by a Vercel design engineer (ex-Arc). Use it as the checklist for hover intent, focus, press, and layout shifts on every asset in `assets-motion.md`. |
| A7 | Things 3 | https://culturedcode.com/things/ | Read | Reviewers point to "unfolding animations" that keep your place: a to-do opens in place, not in a new screen. Model for schedule tasks and exam questions that expand in place. |
| A8 | Arc browser | https://arc.net/ | Read | Per-profile theme "dial" from a subtle wash to strong, and Peek previews. Idea for us: the scene intensity is a dial (off / calm / lively) in Settings, not one fixed level. Note: Arc shuts down on 2026-12-22. |
| A9 | Stripe | https://stripe.com/ | Read (text shows a "wave fallback" image) | A famous moving wave hero with a static fallback image. Lesson: the decorative layer always has a still version (for reduced motion, slow phones and screenshots), and the layout never depends on the animated one. |
| A10 | Motion (the library we already use) examples | https://motion.dev/examples | Read | Copy-ready springs, layout animations, drag and swipe. Source for exact spring settings of the penguin and of list reorder (schedule blocks, tasks). |
| A11 | Duolingo: how its characters are animated | https://blog.duolingo.com/world-character-visemes | Read | Characters are a state machine: idle (blinks, nods), poses, and reactions that blend, built from a small set of parts. Our penguin should work the same way: a few states with rules, not many one-off animations. |
| A12 | Rive: Duolingo's Lily in video call | https://rive.app/blog/duolingo-s-ai-powered-video-call-brings-lily-to-life | Read | Idle has small random gestures so the character never freezes; while the learner talks she leans in, while the AI thinks she tilts her head. Direct model for the penguin's "listening", "thinking" and "tool running" states in chat. |

## (b) Real penguin exhibits and aquarium habitats (8)

These describe the look we borrow. All are official zoo or aquarium pages.

| # | Exhibit | URL | Checked | Look: light, water, rock, ice, colour |
|---|---|---|---|---|
| B1 | Polk Penguin Conservation Center, Detroit Zoo (USA) | https://penguins.detroitzoo.org/ | Read | Building shaped like a tabular iceberg with a crevasse and waterfall; 25-foot-deep water seen through a big acrylic window and two acrylic tunnels (penguins above, around and below you); polar air and sea mist at the entry; projections of icebergs calving. Gives us: the **chat tunnel** and the **landing iceberg**. |
| B2 | SEA LIFE Kelly Tarlton's, Antarctic Ice Adventure, Auckland (NZ) | https://visitsealife.com/auckland/whats-inside/animals/king-gentoo-penguins | Read | Fresh snow made on site and laid every morning (3–5 tonnes a day); icy cold sea water; gentoos build nests from pebbles. Gives us: **morning snow** (shop, first visit of the day) and **pebble nests** (library). |
| B3 | SEA LIFE Melbourne, Penguin Playground (Australia) | https://www.visitsealife.com/melbourne/whats-inside/exhibits/penguin-playground/ | Read | Sub-zero "icy habitat" with falling snow a penguin chases, swimming water, and rocks and ledges the birds use to look over the exhibit. Gives us: **ledges** as perches for the penguin near page headers. |
| B4 | Penguin & Puffin Coast, Saint Louis Zoo (USA) | https://stlzoo.org/zones/the-wild/penguin-and-puffin-coast | Read | Rocky cliffs and icy water; special lighting that imitates the birds' wild light. Gives us: **terraced rock ledges** (schedule, one ledge per day) and a light that follows the time of day. |
| B5 | Penguins Rock, Edinburgh Zoo (UK) | https://www.edinburghzoo.org.uk/webcams/penguin-cam (also https://www.edinburghzoo.org.uk/news/world-penguin-day-2025) | Read | Europe's largest outdoor penguin pool, over 100 gentoo, king and rockhopper penguins; photos show bubble enrichment in the water. Press coverage found in search mentions a carved-rock diving board and a water chute (not on the official pages). Gives us: **bubbles** and the **diving board** (exams). |
| B6 | Penguin Cove, Bird Paradise, Mandai (Singapore) | https://www.mandai.com/en/about-mandai/media-centre/penguin-move-to-bird-paradise-goes-swimmingly.html | Read | Two 7 m deep saltwater acrylic tanks; a domed sky projecting the Aurora Australis; lighting that follows the day-night cycle of the Falkland Islands; rockwork hiding feeders. Gives us: the **aurora** for the night theme, **depth** for progress, and a day-night light. |
| B7 | Penguin Colony, New England Aquarium, Boston (USA) | https://www.neaq.org/penguin-exhibit | Read | About 50 African and rockhopper penguins living around the Giant Ocean Tank; rockhoppers' wild yellow crests. Gives us: a colony around one big central tank, like penguins living around the main content sheet. |
| B8 | Penguin Plunge, Wilder Institute / Calgary Zoo (Canada) | https://calgaryzoo.com/?p=180 | Read | King penguin page; a footbath at the entrance and outdoor access in suitable weather. Gives us: the "**keeper's door**" idea for Settings (behind the scenes, calm). Weakest visual reference; drop it if the lead wants only strong ones. |

What the exhibits have in common, and what the palette takes from them (see `palette.md`):

- **Snow-white light from above**, cold and even (not warm sun). The page sheet stays white.
- **Water that goes from pale ice-blue at the surface to deep blue below.** One water line divides
  "above" (air, ice, snow) from "below" (blue, bubbles). The penguin dives through it.
- **Grey-blue rock and ice ledges** (slate, not brown sand like a tropical reef).
- **One warm colour only: the penguin itself** (king and gentoo beaks and ear patches are orange).
  So warm colours are for the mascot, coins and rewards; the UI stays cold.
- **Night**: low blue light, the aurora projection (green-cyan, no violet), sleeping penguins.

## (c) Writing on motion and interaction (13)

| # | Source | URL | Checked | Takeaway |
|---|---|---|---|---|
| C1 | Emil Kowalski, "Great animations" | https://emilkowal.ski/ui/great-animations | Read | Keep UI motion short (about 300 ms or less), ease-out, purposeful, interruptible, and respect reduced motion. The base of our timing table. |
| C2 | Emil Kowalski, animations.dev course | https://animations.dev/ | Read | The full course behind the `emil-design-eng` skill (CSS and Motion). Reference for implementers. |
| C3 | Material Design 3, Motion | https://m3.material.io/styles/motion/overview | Title only | Known for: easing and duration tokens and spring-based "expressive" motion; exits faster than entries; transitions show where things come from. |
| C4 | Material Design 2, Speed | https://m2.material.io/design/motion/speed.html | Title only | Known for: duration grows with distance and size; small components ~100 ms, large ones longer; exits shorter than entries. |
| C5 | Apple HIG, Motion | https://developer.apple.com/design/human-interface-guidelines/motion | Title only | Known for: motion should be purposeful, brief and optional; never the only carrier of meaning; under Reduce Motion swap big moves for fades. |
| C6 | Apple WWDC18, "Designing Fluid Interfaces" | https://developer.apple.com/videos/play/wwdc2018/803/ | Read | Motion that responds at once, can be interrupted mid-way, uses springs and carries gesture momentum. Basis for the penguin's springs and the Ask sheet drag. |
| C7 | W3C, Understanding SC 2.3.3 Animation from Interactions | https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html | Read | Motion triggered by interaction must be able to be turned off unless essential (AAA); parallax and page-flip are given as non-essential. We meet it with reduced motion plus a Settings switch. |
| C8 | W3C, Understanding SC 2.2.2 Pause, Stop, Hide | https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html | Read | Moving content that starts by itself and lasts over 5 seconds next to other content needs a pause/stop/hide control (level A). Applies to the penguin's idle loop and the scene: a Settings switch and auto-stop. |
| C9 | MDN, `prefers-reduced-motion` | https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion | Read | Values `no-preference` and `reduce`; use it to remove, reduce or replace non-essential motion. |
| C10 | web.dev, prefers-reduced-motion | https://web.dev/articles/prefers-reduced-motion | Read | Design a reduced-motion variant; remove decorative animation, parallax and autoplay for people who get dizzy or migraines. |
| C11 | Val Head, "Designing Safer Web Animation for Motion Sensitivity" (A List Apart) | https://alistapart.com/article/designing-safer-web-animation-for-motion-sensitivity/ | Read | Big-area movement, parallax, and motion over long distances cause trouble; opacity and colour changes rarely do. So under reduced motion we keep fades and drop moves. |
| C12 | Nielsen Norman Group, animation duration | https://www.nngroup.com/articles/animation-duration/ | Read | About 100 ms for small feedback, 200–300 ms for bigger changes like dialogs, entries slightly longer than exits. |
| C13 | Josh W. Comeau, "Accessible Animations in React" | https://www.joshwcomeau.com/react/prefers-reduced-motion/ | Read | "No motion first": enable motion only when the user has not opted out; a hook for JS-driven motion that defaults to reduced. Pattern for our `useMotionLevel` hook. |

## Design-guide inputs (skills, not websites)

- `ui-ux-pro-max` (lead's choice as the design guide). I ran its `--design-system` search for an
  education study app. It suggested claymorphism, an orange/blue palette and Baloo 2 + Comic Neue.
  **I did not take the palette or fonts**: they are for children's apps, clash with the penguin
  exhibit, and Be Vietnam Pro is fixed for Vietnamese diacritics. I took its rules: contrast 4.5:1,
  44 px touch targets, animate 1–2 key elements per view, exits ~60–70 % of entries, stagger
  30–50 ms, interruptible, no blocking input, transform and opacity only, reduced motion.
- `emil-design-eng`: the animation decision framework (how often is it seen → purpose → easing →
  duration), springs for "alive" things, transitions over keyframes for UI that can be
  interrupted, CSS over JS while pages load.

## What the lead needs to decide here

1. Approve, drop or replace any reference above (B8 is the weakest).
2. The three "title only" pages (C3, C4, C5): accept as known guides, or ask for other sources.
