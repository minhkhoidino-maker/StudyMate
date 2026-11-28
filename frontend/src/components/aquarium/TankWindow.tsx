import { useReducedMotion } from 'motion/react'
import { useEffect, useId, useRef, useState, type CSSProperties } from 'react'

import { Mascot, type MascotMood, type MascotPose } from '../Mascot'
import { onPenguinReact } from './penguinBus'
import { useSceneLevel, type SceneLevel } from './sceneSettings'
import { SCENES, type SceneId } from './scenes'

/**
 * The tank window (docs/frontend-design.md, Shell): a decorative aquarium scene at the top of the
 * page sheet, different per page. Fluid: its height follows the sheet's width (56 px on a 360 px
 * phone up to 200 px on an ultrawide), the backdrop spans the whole sheet and the props and the
 * penguin stay inside the content column. aria-hidden, pointer-events: none, never overlapped by
 * content. `mode="backdrop"` draws the chat's tunnel behind the conversation instead, faint
 * enough that text on it keeps ≥ 4.5:1 (docs/agents/agent2/palette.md, Chat backdrop).
 */
export function TankWindow({
  scene,
  mode = 'band',
  onInView,
}: {
  scene: SceneId | 'quiet'
  mode?: 'band' | 'backdrop'
  /** Tells the shell whether the band is on screen (the seat penguin shows when it is not). */
  onInView?: (inView: boolean) => void
}) {
  const [level] = useSceneLevel()
  const reduced = useReducedMotion() ?? false
  const box = useRef<HTMLDivElement>(null)
  const onInViewRef = useRef(onInView)
  useEffect(() => {
    onInViewRef.current = onInView
  })

  useEffect(() => {
    const el = box.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(([entry]) => onInViewRef.current?.(entry.isIntersecting), {
      threshold: 0.35,
    })
    io.observe(el)
    return () => {
      io.disconnect()
      onInViewRef.current?.(false)
    }
  }, [scene])

  if (level === 'off') return null

  if (scene === 'quiet') {
    return (
      <div
        ref={box}
        aria-hidden
        className="pointer-events-none relative -mx-4 -mt-6 mb-6 h-6 overflow-hidden md:-mx-8 md:-mt-9 md:mb-8"
      >
        <Backdrop water={55} />
      </div>
    )
  }

  const moving = level === 'lively' && !reduced

  if (mode === 'backdrop') {
    return (
      <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
        <ChatTunnel moving={moving} />
      </div>
    )
  }

  return (
    <div ref={box} className="-mx-4 -mt-6 mb-6 md:-mx-8 md:-mt-9 md:mb-8">
      <SceneBand scene={scene} className="tank-window" />
    </div>
  )
}

/**
 * One aquarium scene as a band: sky and water across its full width, the props and the penguin
 * actor inside a centred content column. Used by the tank window and by the signed-out pages
 * (auth entrance, landing) and onboarding; the caller gives the height (className/style).
 * `shift` moves the penguin along (onboarding steps); `rest` overrides the pose it rests in.
 */
export function SceneBand({
  scene,
  className = '',
  style,
  shift,
  rest,
}: {
  scene: SceneId
  className?: string
  style?: CSSProperties
  shift?: string
  rest?: MascotPose
}) {
  const [level] = useSceneLevel()
  const reduced = useReducedMotion() ?? false
  if (level === 'off') return null
  const spec = SCENES[scene]
  const moving = level === 'lively' && !reduced
  return (
    <div
      aria-hidden
      data-scene={scene}
      className={`pointer-events-none relative overflow-hidden ${className}`}
      style={style}
    >
      <Backdrop water={spec.water} />
      {moving && spec.water !== null && <WaterLife water={spec.water} />}
      <div className="relative mx-auto h-full max-w-6xl px-4 md:px-8">
        <div className="relative h-full">
          {spec.props}
          <PenguinActor
            key={scene}
            scene={scene}
            level={level}
            reduced={reduced}
            shift={shift}
            rest={rest ?? spec.rest ?? 'stand'}
          />
        </div>
      </div>
    </div>
  )
}

/** Sky, water and the water line, stretched over the whole band. */
function Backdrop({ water }: { water: number | null }) {
  const id = useId().replace(/:/g, '')
  return (
    <svg
      viewBox="0 0 100 100"
      preserveAspectRatio="none"
      className="absolute inset-0 size-full"
      aria-hidden
    >
      <defs>
        <linearGradient id={`sky-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--color-scene-sky)" />
          <stop offset="1" stopColor="var(--color-scene-ice)" />
        </linearGradient>
        <linearGradient id={`water-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--color-scene-water)" />
          <stop offset="1" stopColor="var(--color-scene-deep)" />
        </linearGradient>
      </defs>
      <rect width="100" height="100" fill={`url(#sky-${id})`} />
      <path
        className="aurora"
        d="M0 22C18 8 30 30 50 16S82 6 100 18V30C82 18 66 30 50 26S20 22 0 34Z"
        fill="var(--color-scene-caustic)"
        opacity="0.18"
      />
      {water !== null && (
        <>
          <rect y={water} width="100" height={100 - water} fill={`url(#water-${id})`} />
          <rect
            y={water}
            width="100"
            height="1.2"
            fill="var(--color-scene-caustic)"
            opacity="0.7"
          />
        </>
      )}
    </svg>
  )
}

/** Light drifting on the water and a few bubbles: lively only, 3 rounds, then still. */
function WaterLife({ water }: { water: number }) {
  return (
    <div className="absolute inset-x-0 bottom-0 overflow-hidden" style={{ top: `${water}%` }}>
      <svg
        viewBox="0 0 400 40"
        preserveAspectRatio="none"
        className="caustic-drift absolute inset-y-0 left-0 h-full w-[200%]"
        aria-hidden
      >
        {[10, 22, 32].map((y, i) => (
          <path
            key={y}
            d={`M0 ${y}${Array.from({ length: 8 }, (_, k) => ` Q${k * 50 + 25} ${y + (k % 2 ? 4 : -4)} ${k * 50 + 50} ${y}`).join('')}`}
            stroke="var(--color-scene-caustic)"
            strokeWidth="1.2"
            vectorEffect="non-scaling-stroke"
            fill="none"
            opacity={0.45 - i * 0.12}
          />
        ))}
      </svg>
      {[18, 47, 81].map((left, i) => (
        <span
          key={left}
          className="bubble-rise absolute bottom-0 size-1.5 rounded-full bg-scene-caustic"
          style={{ left: `${left}%`, animationDelay: `${i * 1.7}s` }}
        />
      ))}
    </div>
  )
}

/** The chat's acrylic tunnel behind the conversation, faint (opacities checked in palette.md). */
function ChatTunnel({ moving }: { moving: boolean }) {
  const id = useId().replace(/:/g, '')
  return (
    <>
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="absolute inset-0 size-full"
        aria-hidden
      >
        <defs>
          <linearGradient id={`tunnel-${id}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="var(--color-scene-water)" stopOpacity="0.1" />
            <stop offset="0.6" stopColor="var(--color-scene-water)" stopOpacity="0.2" />
            <stop offset="1" stopColor="var(--color-scene-deep)" stopOpacity="0.25" />
          </linearGradient>
        </defs>
        <rect width="100" height="100" fill={`url(#tunnel-${id})`} />
        {/* the arch of the tunnel glass */}
        <path
          d="M2 100V38Q50 -14 98 38V100"
          stroke="var(--color-scene-caustic)"
          strokeOpacity="0.15"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
          fill="none"
        />
        <path
          d="M8 100V42Q50 -4 92 42V100"
          stroke="var(--color-scene-caustic)"
          strokeOpacity="0.12"
          strokeWidth="1"
          vectorEffect="non-scaling-stroke"
          fill="none"
        />
      </svg>
      {/* bubbles stay as faint as the rest of the backdrop (text on top keeps 4.5:1) */}
      {moving &&
        [12, 30, 70, 88].map((left, i) => (
          <span
            key={left}
            className="bubble-rise tunnel-bubble absolute bottom-0 size-2 rounded-full bg-scene-caustic/20"
            style={{ left: `${left}%`, animationDelay: `${i * 2.3}s` }}
          />
        ))}
    </>
  )
}

const recent = new Map<string, number>() // scene -> last act, so a revisit does not replay it
const REPLAY_AFTER_MS = 5 * 60_000
const REACT_MS = 1_200

/**
 * The penguin actor (docs/agents/agent2/penguin.md). States: `enter` plays the page's act once
 * (skipped on a revisit within 5 minutes, in a hidden tab, and under reduced motion), then
 * `idle`. Any pointer or key input during the act jumps it to the end. Reactions from
 * penguinReact() swap the face for a moment with a small hop. Hidden under 768 px; never takes
 * a click (the whole band is pointer-events: none and aria-hidden).
 */
function PenguinActor({
  scene,
  level,
  reduced,
  shift,
  rest,
}: {
  scene: SceneId
  level: SceneLevel
  reduced: boolean
  shift?: string
  rest: MascotPose
}) {
  const [state, setState] = useState<'enter' | 'idle'>(() => {
    const last = recent.get(scene) ?? 0
    const skip = reduced || document.hidden || Date.now() - last < REPLAY_AFTER_MS
    return skip ? 'idle' : 'enter'
  })
  const [reaction, setReaction] = useState<MascotMood | null>(null)

  useEffect(() => {
    recent.set(scene, Date.now())
    if (state !== 'enter') return
    const done = () => setState('idle')
    const timer = window.setTimeout(done, 1_900)
    window.addEventListener('pointerdown', done, { once: true })
    window.addEventListener('keydown', done, { once: true })
    return () => {
      window.clearTimeout(timer)
      window.removeEventListener('pointerdown', done)
      window.removeEventListener('keydown', done)
    }
  }, [scene, state])

  useEffect(() => {
    let timer: number | undefined
    const off = onPenguinReact((mood) => {
      setReaction(mood)
      window.clearTimeout(timer)
      timer = window.setTimeout(() => setReaction(null), REACT_MS)
    })
    return () => {
      off()
      window.clearTimeout(timer)
    }
  }, [])

  const { end, actPoses = [] } = SCENES[scene]
  const acting = state === 'enter'
  const layered = acting && actPoses.length > 0
  return (
    // `shift` moves the whole penguin along with a transition (onboarding steps)
    <div
      className="actor-shift absolute inset-0 hidden md:block"
      style={shift ? { transform: shift } : undefined}
    >
      <div className={`absolute inset-0 ${acting ? `act-track act-${scene}` : ''}`}>
        <div
          className={`penguin-actor absolute aspect-square h-[58%] ${acting ? `act-pose act-${scene}-pose` : ''} ${
            reaction && !reduced ? 'actor-hop' : ''
          }`}
          style={{ right: end.right, bottom: end.bottom }}
        >
          {/* The resting pose; during an act with extra poses it waits (opacity) until the end */}
          <Mascot
            size={120}
            pose={rest}
            rim
            mood={reaction ?? 'happy'}
            greet={level === 'lively' && !reduced && !acting && rest === 'stand'}
            bubble="left"
            lines="shop.chatLines"
            className={`block size-full [&_svg]:size-full ${layered ? `act-layer act-${scene}-rest` : ''}`}
          />
          {layered &&
            actPoses.map((pose, i) => (
              <Mascot
                key={pose}
                size={120}
                pose={pose}
                rim
                className={`act-layer act-${scene}-l${i} absolute inset-0 size-full`}
              />
            ))}
        </div>
      </div>
    </div>
  )
}

/** The entrance scene behind the sign-in, sign-up and password forms (bottom of the page). */
export function EntranceScene() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-x-0 bottom-0 h-[clamp(120px,26vh,300px)]"
    >
      <SceneBand scene="entrance" className="h-full" />
    </div>
  )
}
