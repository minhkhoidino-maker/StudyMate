import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

/**
 * Cánh Cụt, StudyMate's penguin mascot (PRG-08): a flat, round cartoon penguin that wears the
 * skins the student bought. Pure SVG drawn from tokens (--color-mascot-*, --color-sun/coral/mint/
 * sea), so it follows light and dark mode. Decorative by default; pass `label` to give it a name.
 *
 * `greet`: once per visit, a few seconds after the page settles, it waves a wing and says a
 * random line (cheer-up or playful, from `lines` in i18n) with a cute face. Only the one "actor"
 * penguin on a screen greets (docs/agents/agent2/penguin.md); every other penguin is a still
 * picture. Never in a hidden tab, never with prefers-reduced-motion.
 * `pose="sit"`: sitting on an edge with its feet hanging in front. In the aquarium scenes:
 * `toboggan` (sliding on its belly, head first), `swim` (horizontal, a flipper stroking) and
 * `dive` (head down, wings swept back). `rim`: a moonlight outline in the dark theme, so the dark
 * body stays visible on night water (--color-mascot-rim, docs/agents/agent2/palette.md).
 */
export type MascotPose = 'stand' | 'sit' | 'toboggan' | 'swim' | 'dive'
export type MascotMood = 'happy' | 'cheer' | 'sad' | 'think' | 'love' | 'wink' | 'wow'

const FIRST_GREET_MS = 8_000 // after the page-start act, so the two never overlap
const GREET_SHOWN_MS = 2_600
const GREET_MOODS: MascotMood[] = ['cheer', 'love', 'wink', 'wow', 'happy']

// The scene poses turn the whole body (head first) and set the wings; feet trail at the tail
const TURN: Partial<Record<MascotPose, string>> = {
  toboggan: 'rotate(80 100 104)',
  swim: 'rotate(72 100 104)',
  dive: 'rotate(168 100 104)',
}
function wingTransforms(pose: MascotPose, holding: boolean): [string, string] {
  if (pose === 'toboggan') return ['rotate(4 45 124)', 'rotate(-4 155 124)'] // tucked in, sliding
  if (pose === 'swim') return ['rotate(58 45 98)', 'rotate(-26 155 124)'] // one flipper strokes
  if (pose === 'dive') return ['rotate(-6 45 124)', 'rotate(6 155 124)'] // swept back, streamlined
  return [
    'rotate(16 45 124)',
    holding ? 'rotate(-62 151 98) rotate(-16 155 124)' : 'rotate(-16 155 124)',
  ]
}

const C = {
  body: 'var(--color-mascot-body)',
  belly: 'var(--color-mascot-belly)',
  beak: 'var(--color-mascot-beak)',
  ink: 'var(--color-mascot-ink)',
  blush: 'var(--color-mascot-blush)',
  sun: 'var(--color-sun)',
  coral: 'var(--color-coral)',
  mint: 'var(--color-mint)',
  sea: 'var(--color-sea)',
  white: 'var(--color-snow)',
  red: 'var(--color-berry)',
  green: 'var(--color-pine)',
  gold: 'var(--color-gold)',
}

// An egg-shaped body; the white face and belly sit inside it
const BODY =
  'M100 22C139 22 158 58 158 102C158 152 138 184 100 184C62 184 42 152 42 102C42 58 61 22 100 22Z'
const BELLY =
  'M100 50C116 38 142 48 140 78C152 106 148 148 130 168C118 180 82 180 70 168C52 148 48 106 60 78C58 48 84 38 100 50Z'

function pick<T>(items: T[], not?: T): T {
  const pool = items.length > 1 ? items.filter((x) => x !== not) : items
  return pool[Math.floor(Math.random() * pool.length)]
}

function reducedMotion(): boolean {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
}

/** A random line and cute face, shown once per visit (F2/F3: it used to talk every 10 s, also in
 *  a hidden tab, and two penguins on one page talked over each other). */
function useGreeting(greet: boolean, linesKey: string) {
  const { t } = useTranslation()
  const [shown, setShown] = useState<{ line: string; mood: MascotMood } | null>(null)
  const last = useRef<string>('')
  const hide = useRef<number | undefined>(undefined)

  const say = () => {
    const lines = t(linesKey, { returnObjects: true }) as unknown
    const pool = Array.isArray(lines) && lines.length ? (lines as string[]) : [t('shop.hello')]
    const line = pick(pool, last.current)
    last.current = line
    setShown({ line, mood: pick(GREET_MOODS) })
    window.clearTimeout(hide.current)
    hide.current = window.setTimeout(() => setShown(null), GREET_SHOWN_MS)
  }
  const sayRef = useRef(say)
  useEffect(() => {
    sayRef.current = say // the timer always calls the latest version
  })

  useEffect(() => {
    if (!greet || reducedMotion()) return
    let timer: number | undefined
    const start = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => {
        if (document.hidden) return // waits for the tab to come back (below)
        sayRef.current()
        document.removeEventListener('visibilitychange', onVisible)
      }, FIRST_GREET_MS)
    }
    const onVisible = () => {
      if (document.hidden) window.clearTimeout(timer)
      else start()
    }
    document.addEventListener('visibilitychange', onVisible)
    if (!document.hidden) start()
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [greet])
  useEffect(() => () => window.clearTimeout(hide.current), [])

  return shown
}

export function Mascot({
  wearing = [],
  mood = 'happy',
  size = 120,
  label,
  className = '',
  greet = false,
  lines = 'shop.lines',
  bubble = 'right',
  pose = 'stand',
  holding,
  rim = false,
}: {
  wearing?: string[]
  mood?: MascotMood
  size?: number
  label?: string
  className?: string
  greet?: boolean
  pose?: MascotPose
  /** A moonlight outline in the dark theme (scene penguins). */
  rim?: boolean
  /** Something in its wing: a telescope while the AI is looking for an answer (IDEA-006). */
  holding?: 'telescope'
  /** i18n key of the list of lines it says when greeting. */
  lines?: string
  /** Which side the speech bubble opens to (left in a right-hand corner). */
  bubble?: 'right' | 'left'
}) {
  const clip = `mascot-${useId().replace(/:/g, '')}`
  const has = (id: string) => wearing.includes(id)
  const shown = useGreeting(greet, lines)
  const sitting = pose === 'sit'
  const turn = TURN[pose]
  const [leftWing, rightWing] = wingTransforms(pose, !!holding)
  // A greeting brightens the face, but a sad result keeps its comforting look
  const face = shown && mood !== 'sad' ? shown.mood : mood
  const art = (
    <svg
      viewBox="0 0 200 200"
      width={size}
      height={size}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={greet ? undefined : className}
    >
      <defs>
        <clipPath id={clip}>
          <path d={BODY} />
        </clipPath>
      </defs>
      {pose === 'stand' && (
        <>
          <ellipse cx="100" cy="191" rx="54" ry="6" fill={C.ink} opacity="0.12" />
          {/* feet */}
          <ellipse cx="80" cy="183" rx="17" ry="7" fill={C.beak} />
          <ellipse cx="120" cy="183" rx="17" ry="7" fill={C.beak} />
        </>
      )}
      <g transform={turn}>
        {turn && (
          <>
            {/* feet trail at the tail; a toboggan kicks up a little snow */}
            <ellipse cx="88" cy="188" rx="8" ry="13" fill={C.beak} transform="rotate(10 88 188)" />
            <ellipse
              cx="112"
              cy="188"
              rx="8"
              ry="13"
              fill={C.beak}
              transform="rotate(-10 112 188)"
            />
            {pose === 'toboggan' &&
              [
                [84, 200],
                [100, 203],
                [116, 199],
              ].map(([x, y]) => (
                <circle key={x} cx={x} cy={y} r="3.5" fill={C.white} opacity="0.85" />
              ))}
          </>
        )}
        {rim && (
          <g
            className="mascot-rim"
            fill="none"
            stroke="var(--color-mascot-rim)"
            strokeWidth="6"
            strokeLinejoin="round"
          >
            <path d={BODY} />
            <ellipse cx="45" cy="124" rx="11" ry="32" transform={leftWing} />
            <ellipse cx="155" cy="124" rx="11" ry="32" transform={rightWing} />
          </g>
        )}
        <path d={BODY} fill={C.body} />
        <path d={BELLY} fill={C.belly} />
        <Body clip={clip} has={has} />
        {/* wings: the right one waves hello (mascot-wing in index.css) */}
        <ellipse cx="45" cy="124" rx="11" ry="32" fill={C.body} transform={leftWing} />
        <g className="mascot-wing">
          <ellipse cx="155" cy="124" rx="11" ry="32" fill={C.body} transform={rightWing} />
        </g>
        <Face mood={face} />
        <Neck has={has} />
        {has('glasses') && <Glasses />}
        <Head has={has} />
        {holding === 'telescope' && <Telescope />}
      </g>
      {pose === 'swim' && (
        <g fill={C.white} stroke={C.sea} strokeWidth="2" opacity="0.9">
          {/* bubbles ahead of the beak */}
          <circle cx="184" cy="74" r="5" />
          <circle cx="193" cy="58" r="3.5" />
        </g>
      )}
      {sitting && (
        <>
          {/* sitting on an edge: the feet hang down in front */}
          <ellipse cx="82" cy="186" rx="9" ry="12" fill={C.beak} transform="rotate(14 82 186)" />
          <ellipse cx="118" cy="186" rx="9" ry="12" fill={C.beak} transform="rotate(-14 118 186)" />
        </>
      )}
    </svg>
  )
  if (!greet) return art
  return (
    <span
      className={`inline-block ${/\b(absolute|fixed)\b/.test(className) ? '' : 'relative'} ${shown ? 'mascot-waving' : ''} ${className}`}
    >
      {art}
      <span
        aria-live="polite"
        className={`mascot-bubble pointer-events-none absolute -top-2 w-max max-w-48 rounded-2xl bg-ink px-3 py-1.5 text-xs leading-snug font-bold text-surface shadow-lg ${
          bubble === 'right'
            ? 'left-[60%] [--bubble-origin:left_bottom]'
            : 'right-[60%] [--bubble-origin:right_bottom]'
        } ${shown ? 'is-shown' : ''}`}
      >
        {shown?.line}
      </span>
    </span>
  )
}

/** A small telescope held to the right eye; it sweeps slowly (mascot-scan in index.css). */
function Telescope() {
  return (
    <g className="mascot-scan">
      <g transform="rotate(-16 120 84)">
        <rect x="112" y="76" width="16" height="16" rx="4" fill={C.ink} />
        <rect x="126" y="72" width="40" height="24" rx="5" fill={C.sea} />
        <rect x="142" y="72" width="5" height="24" fill={C.white} fillOpacity="0.45" />
        <rect x="163" y="68" width="11" height="32" rx="4" fill={C.gold} />
      </g>
    </g>
  )
}

function Face({ mood }: { mood: MascotMood }) {
  const eyeY = mood === 'sad' ? 86 : 84
  const arc = (x: number) => (
    <path
      d={`M${x - 7} 86Q${x} 77 ${x + 7} 86`}
      stroke={C.ink}
      strokeWidth="4"
      fill="none"
      strokeLinecap="round"
    />
  )
  const dot = (x: number, r = 6.5) => (
    <>
      <circle cx={x} cy={eyeY} r={r} fill={C.ink} />
      <circle cx={x + 2.5} cy={eyeY - 2.5} r="2.2" fill={C.white} />
    </>
  )
  const heart = (x: number) => (
    <path
      d={`M${x} 92C${x - 12} 84 ${x - 9} 74 ${x - 3} 76C${x - 1} 76.5 ${x} 78 ${x} 79C${x} 78 ${x + 1} 76.5 ${x + 3} 76C${x + 9} 74 ${x + 12} 84 ${x} 92Z`}
      fill={C.red}
    />
  )
  return (
    <g>
      <ellipse cx="72" cy="101" rx="8" ry="5" fill={C.blush} opacity={mood === 'love' ? 1 : 0.75} />
      <ellipse
        cx="128"
        cy="101"
        rx="8"
        ry="5"
        fill={C.blush}
        opacity={mood === 'love' ? 1 : 0.75}
      />
      {mood === 'cheer' ? (
        <>
          {arc(84)}
          {arc(116)}
        </>
      ) : mood === 'love' ? (
        <>
          {heart(84)}
          {heart(116)}
        </>
      ) : mood === 'wink' ? (
        <>
          {dot(84)}
          {arc(116)}
        </>
      ) : mood === 'wow' ? (
        <>
          {dot(84, 8)}
          {dot(116, 8)}
        </>
      ) : (
        <>
          {dot(84)}
          {dot(116)}
          {mood === 'sad' && (
            <>
              <path d="M75 79L91 74" stroke={C.ink} strokeWidth="3" strokeLinecap="round" />
              <path d="M125 79L109 74" stroke={C.ink} strokeWidth="3" strokeLinecap="round" />
            </>
          )}
          {mood === 'think' && (
            <path d="M108 73L124 70" stroke={C.ink} strokeWidth="3" strokeLinecap="round" />
          )}
        </>
      )}
      {/* sad brows slope up toward the middle (worried, not angry: E2E-10). beak: open when cheering or amazed, pointing down when sad */}
      {mood === 'cheer' || mood === 'love' ? (
        <>
          <path d="M89 96Q100 90 111 96L100 101Z" fill={C.beak} />
          <path d="M91 101L100 99L109 101Q100 112 91 101Z" fill={C.beak} />
        </>
      ) : mood === 'wow' ? (
        <>
          <path d="M90 95Q100 89 110 95L100 99Z" fill={C.beak} />
          <ellipse cx="100" cy="104" rx="6" ry="5" fill={C.beak} />
        </>
      ) : mood === 'sad' ? (
        <path d="M90 98Q100 92 110 98Q100 108 90 98Z" fill={C.beak} />
      ) : (
        <path d="M89 96Q100 90 111 96Q100 107 89 96Z" fill={C.beak} />
      )}
    </g>
  )
}

/** Clothes on the body, clipped to the penguin's outline (PRG-08 body slot). */
function Body({ clip, has }: { clip: string; has: (id: string) => boolean }) {
  if (has('hoodie'))
    return (
      <g clipPath={`url(#${clip})`}>
        <rect x="0" y="118" width="200" height="80" fill={C.sea} />
        <path
          d="M58 118Q100 136 142 118"
          stroke={C.ink}
          strokeWidth="4"
          fill="none"
          opacity="0.25"
        />
        <rect x="76" y="150" width="48" height="22" rx="10" fill={C.ink} opacity="0.18" />
        <path
          d="M92 124L90 142M108 124L110 142"
          stroke={C.white}
          strokeWidth="2.5"
          strokeLinecap="round"
        />
      </g>
    )
  if (has('xmas_sweater'))
    return (
      <g clipPath={`url(#${clip})`}>
        <rect x="0" y="118" width="200" height="80" fill={C.red} />
        <path
          d="M30 148L40 140L50 148L60 140L70 148L80 140L90 148L100 140L110 148L120 140L130 148L140 140L150 148L160 140L170 148"
          stroke={C.white}
          strokeWidth="4"
          fill="none"
          strokeLinejoin="round"
        />
        <path d="M100 154L90 172H110Z" fill={C.green} />
        <circle cx="100" cy="152" r="3" fill={C.gold} />
        {[60, 140, 76, 124].map((x, i) => (
          <circle key={x} cx={x} cy={i < 2 ? 166 : 130} r="3" fill={C.white} />
        ))}
      </g>
    )
  if (has('ao_dai'))
    return (
      <g clipPath={`url(#${clip})`}>
        <rect x="0" y="116" width="200" height="82" fill={C.red} />
        <rect x="78" y="112" width="44" height="10" rx="4" fill={C.gold} />
        <path d="M100 122L100 190" stroke={C.gold} strokeWidth="3" />
        <path d="M100 126Q120 130 132 124" stroke={C.gold} strokeWidth="3" fill="none" />
        {[
          [70, 150],
          [130, 160],
          [84, 172],
          [118, 142],
        ].map(([x, y]) => (
          <circle key={`${x}-${y}`} cx={x} cy={y} r="5" fill={C.gold} opacity="0.85" />
        ))}
      </g>
    )
  return null
}

function Neck({ has }: { has: (id: string) => boolean }) {
  if (has('bow_tie'))
    return (
      <g>
        <path d="M100 122L80 111V133Z" fill={C.coral} />
        <path d="M100 122L120 111V133Z" fill={C.coral} />
        <circle cx="100" cy="122" r="5" fill={C.red} />
      </g>
    )
  if (has('scarf'))
    return (
      <g>
        <path d="M48 112Q100 130 152 112L154 126Q100 144 46 126Z" fill={C.mint} />
        <rect
          x="118"
          y="122"
          width="16"
          height="34"
          rx="6"
          fill={C.mint}
          transform="rotate(-8 126 139)"
        />
        <path d="M120 152L134 150" stroke={C.white} strokeWidth="3" opacity="0.7" />
      </g>
    )
  return null
}

function Glasses() {
  return (
    <g fill="none" stroke={C.ink} strokeWidth="3.5">
      <circle cx="84" cy="84" r="13" fill={C.white} fillOpacity="0.18" />
      <circle cx="116" cy="84" r="13" fill={C.white} fillOpacity="0.18" />
      <path d="M97 83Q100 79 103 83" />
    </g>
  )
}

function Head({ has }: { has: (id: string) => boolean }) {
  if (has('santa_hat'))
    return (
      <g>
        <path
          d="M54 54C60 22 98 4 140 18C154 24 166 36 170 50L150 52C140 38 128 32 118 32C100 32 86 40 78 54Z"
          fill={C.red}
        />
        <rect x="48" y="46" width="104" height="16" rx="8" fill={C.white} />
        <circle cx="168" cy="52" r="10" fill={C.white} />
      </g>
    )
  if (has('grad_cap'))
    return (
      <g>
        <path d="M66 34V50Q100 62 134 50V34Z" fill={C.ink} />
        <path d="M100 8L160 26L100 44L40 26Z" fill={C.ink} />
        <path d="M100 26L150 32V54" stroke={C.sun} strokeWidth="3" fill="none" />
        <circle cx="150" cy="56" r="5" fill={C.sun} />
      </g>
    )
  if (has('beanie'))
    return (
      <g>
        <path d="M54 58C54 18 146 18 146 58Z" fill={C.coral} />
        <rect x="50" y="50" width="100" height="14" rx="7" fill={C.red} />
        <circle cx="100" cy="20" r="10" fill={C.white} />
        {[66, 82, 98, 114, 130].map((x) => (
          <path key={x} d={`M${x} 52V62`} stroke={C.white} strokeWidth="2" opacity="0.5" />
        ))}
      </g>
    )
  return null
}
