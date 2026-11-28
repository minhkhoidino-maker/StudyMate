import type { CSSProperties, ReactNode } from 'react'

import type { MascotPose } from '../Mascot'

/**
 * The aquarium scenes (docs/agents/agent2/palette.md, "Per-page scenes"). Pure SVG drawn from
 * the --color-scene-* tokens, decorative only. Each scene has a water level (percent from the top
 * of the band), the props drawn inside the content column, and where the penguin ends its
 * page-start act.
 */
export type SceneId =
  | 'dashboard'
  | 'schedule'
  | 'exams'
  | 'library'
  | 'progress'
  | 'shop'
  | 'settings'
  | 'chat'
  | 'entrance'
  | 'landing'
  | 'onboarding'

/** Which scene a route shows; null = a focus page with only a still water line ("quiet tank"). */
export function sceneFor(pathname: string, search: string): SceneId | 'quiet' | null {
  if (pathname.startsWith('/exams/take/')) return 'quiet'
  if (pathname.startsWith('/library') && new URLSearchParams(search).has('file')) return 'quiet'
  const area = pathname.split('/')[1]
  const scenes: SceneId[] = [
    'dashboard',
    'schedule',
    'exams',
    'library',
    'progress',
    'shop',
    'settings',
    'chat',
  ]
  return (scenes as string[]).includes(area) ? (area as SceneId) : null
}

export type SceneSpec = {
  /** water line, percent from the top of the band; null = no water (a wall) */
  water: number | null
  /** where the penguin stands at the end of its act, inside the content column */
  end: { right: string; bottom: string }
  props: ReactNode
  /** extra poses shown in turn during the page-start act (styles/aquarium.css times them) */
  actPoses?: MascotPose[]
  /** the pose it rests in after the act (default: standing) */
  rest?: MascotPose
}

const C = {
  sky: 'var(--color-scene-sky)',
  ice: 'var(--color-scene-ice)',
  rock: 'var(--color-scene-rock)',
  water: 'var(--color-scene-water)',
  deep: 'var(--color-scene-deep)',
  caustic: 'var(--color-scene-caustic)',
  snow: 'var(--color-mascot-rim)', // white snow by day, a moonlit edge at night
}

/** A prop anchored in the band: its height is a share of the band, its width follows. */
function Prop({
  viewBox,
  style,
  children,
}: {
  viewBox: string
  style: CSSProperties
  children: ReactNode
}) {
  return (
    <svg
      viewBox={viewBox}
      preserveAspectRatio="xMidYMax meet"
      className="absolute"
      style={style}
      aria-hidden
    >
      {children}
    </svg>
  )
}

export const SCENES: Record<SceneId, SceneSpec> = {
  // The main viewing window: an ice shelf sloping into the water, a floe on the right
  dashboard: {
    water: 62,
    end: { right: '4.5%', bottom: '34%' },
    actPoses: ['toboggan', 'swim'],
    props: (
      <>
        {/* the shelf's flat top continues to the band's left edge, outside the column */}
        <div
          className="absolute right-full bottom-0 w-screen border-t-[3px] bg-scene-ice"
          style={{ top: '44%', borderColor: C.snow }}
        />
        <Prop viewBox="0 0 320 100" style={{ left: 0, bottom: 0, height: '100%' }}>
          <path d="M0 44H150Q205 46 250 66L320 100H0Z" fill={C.ice} />
          <path d="M0 44H150Q205 46 250 66" stroke={C.snow} strokeWidth="3" fill="none" />
          <path d="M40 62H120M70 76H170" stroke={C.water} strokeWidth="2" opacity="0.5" />
        </Prop>
        <Prop viewBox="0 0 160 40" style={{ right: '4%', bottom: '30%', height: '14%' }}>
          <path d="M8 14Q30 2 80 4Q132 2 152 14L140 34Q80 40 20 34Z" fill={C.ice} />
          <path d="M8 14Q30 2 80 4Q132 2 152 14" stroke={C.snow} strokeWidth="3" fill="none" />
        </Prop>
      </>
    ),
  },
  // Rock ledges stepping down to the water, one per weekday; snow on the tops
  schedule: {
    water: 80,
    end: { right: '12%', bottom: '44%' },
    props: (
      <Prop viewBox="0 0 600 100" style={{ right: 0, bottom: 0, height: '100%' }}>
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <rect x={i * 112} y={22 + i * 11} width="128" height="100" rx="6" fill={C.rock} />
            <rect x={i * 112} y={22 + i * 11} width="128" height="5" rx="2.5" fill={C.snow} />
          </g>
        ))}
      </Prop>
    ),
  },
  // A carved-rock diving board over a deep pool
  exams: {
    water: 70,
    // standing at the tip of the board (the board scales with the band height)
    end: { right: 'calc(var(--band-h) * 1.6)', bottom: '43%' },
    actPoses: ['swim'],
    props: (
      <Prop viewBox="0 0 260 100" style={{ right: 0, bottom: 0, height: '100%' }}>
        <path d="M150 30Q170 20 260 24V100H140Q132 60 150 30Z" fill={C.rock} />
        <path d="M40 52H170V60H46Q38 58 40 52Z" fill={C.rock} />
        <path d="M40 52H170" stroke={C.snow} strokeWidth="2" />
        {[60, 80, 100].map((x, i) => (
          <circle key={x} cx={x} cy={82 + i * 4} r={2.5 - i * 0.5} fill={C.caustic} opacity="0.7" />
        ))}
      </Prop>
    ),
  },
  // A pebble beach at the water's edge with a pebble nest (files are pebbles)
  library: {
    water: 74,
    end: { right: '10%', bottom: '28%' },
    props: (
      <Prop viewBox="0 0 600 40" style={{ right: 0, bottom: '18%', height: '22%' }}>
        {Array.from({ length: 22 }, (_, i) => (
          <ellipse
            key={i}
            cx={14 + i * 27 + (i % 3) * 4}
            cy={28 - (i % 2) * 3}
            rx={10 + (i % 4)}
            ry={6 + (i % 3)}
            fill={i % 3 === 0 ? C.ice : C.rock}
          />
        ))}
        <path d="M470 30Q500 6 530 30Z" fill={C.rock} />
        <ellipse cx="500" cy="14" rx="9" ry="5" fill={C.ice} />
      </Prop>
    ),
  },
  // The deep tank with a depth gauge on the glass
  progress: {
    water: 26,
    end: { right: '14%', bottom: '18%' },
    actPoses: ['dive'],
    props: (
      <Prop viewBox="0 0 40 100" style={{ right: '3%', bottom: 0, height: '100%' }}>
        {[34, 46, 58, 70, 82, 94].map((y, i) => (
          <rect
            key={y}
            x={i % 2 ? 18 : 10}
            y={y}
            width={i % 2 ? 14 : 22}
            height="2"
            fill={C.caustic}
            opacity="0.8"
          />
        ))}
      </Prop>
    ),
  },
  // Morning snowfall over an iceberg
  shop: {
    water: 80,
    end: { right: '24%', bottom: '22%' },
    props: (
      <Prop viewBox="0 0 220 100" style={{ right: '2%', bottom: 0, height: '100%' }}>
        <path d="M20 82L70 20L110 40L150 8L210 82Z" fill={C.ice} />
        <path d="M70 20L110 40L150 8" stroke={C.snow} strokeWidth="4" fill="none" />
        <path d="M110 40L120 82M150 8L160 60" stroke={C.water} strokeWidth="2" opacity="0.45" />
      </Prop>
    ),
  },
  // The keeper's door: a calm wall with a porthole onto the tank and a thermometer
  settings: {
    water: null,
    end: { right: '6%', bottom: '18%' },
    props: (
      <Prop viewBox="0 0 200 100" style={{ right: '8%', bottom: 0, height: '100%' }}>
        <circle cx="100" cy="50" r="38" fill={C.rock} />
        <circle cx="100" cy="50" r="30" fill={C.water} />
        <path d="M70 58Q100 50 130 58V80H70Z" fill={C.deep} opacity="0.6" />
        <path d="M80 34Q92 26 106 28" stroke={C.caustic} strokeWidth="3" fill="none" />
        <rect x="170" y="22" width="8" height="56" rx="4" fill={C.ice} />
        <rect x="171.5" y="46" width="5" height="30" rx="2.5" fill={C.water} />
      </Prop>
    ),
  },
  // The acrylic tunnel, drawn behind the whole conversation (see TankWindow mode="backdrop")
  chat: {
    water: 0,
    end: { right: '6%', bottom: '10%' },
    props: null,
  },
  // Sign in / up / password: the entrance, an iceberg facade with a crevasse and a waterfall
  entrance: {
    water: 78,
    // left of the form at every width: the form card is at most 384px wide and centred, the
    // column is centred too, so 50% + 216px puts the penguin's right edge clear of the card
    end: { right: 'calc(50% + 216px)', bottom: '20%' },
    props: (
      <Prop viewBox="0 0 360 100" style={{ right: 0, bottom: 0, height: '100%' }}>
        <path d="M0 82L40 30L96 22L150 6L232 14L300 28L360 40V82Z" fill={C.ice} />
        <path
          d="M40 30L96 22L150 6L232 14L300 28L360 40"
          stroke={C.snow}
          strokeWidth="3"
          fill="none"
        />
        {/* the crevasse and its waterfall */}
        <path d="M150 6L136 82H170Z" fill={C.deep} opacity="0.55" />
        <rect x="150" y="30" width="3" height="52" fill={C.caustic} opacity="0.75" />
        <rect x="156" y="40" width="2" height="42" fill={C.caustic} opacity="0.5" />
        <path d="M60 60H120M200 50H280" stroke={C.water} strokeWidth="2" opacity="0.5" />
      </Prop>
    ),
  },
  // Landing: the big glass. An iceberg above the water line, the deep tank below
  landing: {
    water: 48,
    end: { right: '30%', bottom: '14%' },
    actPoses: ['dive'],
    rest: 'swim',
    props: (
      <>
        <Prop viewBox="0 0 300 100" style={{ left: 0, bottom: 0, height: '100%' }}>
          <path d="M0 48L30 18L80 10L120 22L170 48Z" fill={C.ice} />
          <path d="M30 18L80 10L120 22" stroke={C.snow} strokeWidth="3" fill="none" />
          <path d="M0 48H170L140 84L60 92L0 80Z" fill={C.ice} opacity="0.35" />
        </Prop>
        <Prop viewBox="0 0 120 100" style={{ right: '6%', bottom: 0, height: '100%' }}>
          {[20, 44, 70].map((x, i) => (
            <circle key={x} cx={x} cy={88 - i * 22} r={4 - i} fill={C.caustic} opacity="0.6" />
          ))}
        </Prop>
      </>
    ),
  },
  // Onboarding: the first swim. A pool deck on the left, the pool on the right; each step brings
  // the penguin closer to the water (SceneBand's `shift`), the last step it swims.
  onboarding: {
    water: 62,
    end: { right: '14%', bottom: '24%' },
    props: (
      <>
        {/* the deck continues to the band's left edge, outside the column */}
        <div
          className="absolute right-full bottom-0 w-screen border-t-[3px] bg-scene-ice"
          style={{ top: '50%', borderColor: C.snow }}
        />
        <Prop viewBox="0 0 400 100" style={{ left: 0, bottom: 0, height: '100%' }}>
          <path d="M0 50H300V100H0Z" fill={C.ice} />
          <path d="M0 50H300" stroke={C.snow} strokeWidth="3" />
          <path d="M300 50V100" stroke={C.rock} strokeWidth="4" />
        </Prop>
      </>
    ),
  },
}
