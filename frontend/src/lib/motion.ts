import type { Transition } from 'motion/react'

/**
 * Motion values for Motion (JS) components. A mirror of the motion tokens in
 * styles/tokens.css (docs/frontend-design.md, Motion): change both together.
 * Reduced motion is handled once by <MotionConfig reducedMotion="user"> in main.tsx, which
 * drops transforms and keeps opacity, as the reduced-motion rule says.
 */
export const EASE_OUT = [0.23, 1, 0.32, 1] as const
export const EASE_DRAWER = [0.32, 0.72, 0, 1] as const

export const DUR = {
  press: 0.12,
  fast: 0.16,
  page: 0.2,
  panel: 0.24,
  exit: 0.17,
  fade: 0.12,
} as const

/** A panel, drawer or dialog: in with the drawer curve, out faster (F6, F7). */
export const panelIn: Transition = { duration: DUR.panel, ease: EASE_DRAWER }
export const panelOut: Transition = { duration: DUR.exit, ease: EASE_OUT }

/** Menus, popovers, small reveals. */
export const fastIn: Transition = { duration: DUR.fast, ease: EASE_OUT }
export const fastOut: Transition = { duration: DUR.press, ease: EASE_OUT }

/** Layout moves (reorder, tab pill, block settle) and the penguin's hops. */
export const uiSpring: Transition = { type: 'spring', duration: 0.3, bounce: 0 }
export const penguinSpring: Transition = { type: 'spring', duration: 0.5, bounce: 0.2 }
