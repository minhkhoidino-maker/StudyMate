import type { MascotMood } from '../Mascot'

/**
 * Events the penguin actor reacts to (docs/agents/agent2/penguin.md, "Reactions"). Any part of
 * the app can call `penguinReact('cheer')` after something succeeds; the one actor on screen
 * shows the mood for a moment with a small hop. Nothing happens when no actor is visible.
 */
export type PenguinReaction = Extract<MascotMood, 'cheer' | 'sad' | 'wow' | 'love' | 'think'>

const EVENT = 'studymate:penguin'

export function penguinReact(reaction: PenguinReaction) {
  window.dispatchEvent(new CustomEvent<PenguinReaction>(EVENT, { detail: reaction }))
}

export function onPenguinReact(handler: (reaction: PenguinReaction) => void): () => void {
  const listener = (e: Event) => handler((e as CustomEvent<PenguinReaction>).detail)
  window.addEventListener(EVENT, listener)
  return () => window.removeEventListener(EVENT, listener)
}
