import { useSyncExternalStore } from 'react'

/**
 * The aquarium's decorative layer, chosen in Settings (frontend-design: Motion; WCAG 2.2.2).
 *   lively: scenes move a little, the penguin plays at page start and idles
 *   calm:   still scenes; the penguin plays at page start only
 *   off:    no scene band, no penguin actor
 * Plus whether the chat shows the aquarium behind the conversation.
 *
 * Stored on this device for now. The lead decided it belongs on the account
 * (StudyPreferences, added on the schema branch); when that field exists, read and write it there
 * and keep this as the fallback for a signed-out page.
 */
export type SceneLevel = 'lively' | 'calm' | 'off'

const LEVEL_KEY = 'studymate.scenes'
const CHAT_KEY = 'studymate.chatBackdrop'
const EVENT = 'studymate:scenes'

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null // storage blocked: defaults below
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    // storage blocked: the choice lasts until reload
  }
  window.dispatchEvent(new Event(EVENT))
}

function subscribe(onChange: () => void) {
  window.addEventListener(EVENT, onChange)
  window.addEventListener('storage', onChange) // another tab changed it
  return () => {
    window.removeEventListener(EVENT, onChange)
    window.removeEventListener('storage', onChange)
  }
}

function levelNow(): SceneLevel {
  const value = read(LEVEL_KEY)
  return value === 'calm' || value === 'off' ? value : 'lively'
}

function chatNow(): boolean {
  return read(CHAT_KEY) !== '0'
}

/** The current scene level and a setter (SET-03 style device preference). */
export function useSceneLevel(): [SceneLevel, (level: SceneLevel) => void] {
  const level = useSyncExternalStore(subscribe, levelNow, () => 'lively' as SceneLevel)
  return [level, (next) => write(LEVEL_KEY, next)]
}

/** Whether the chat shows the aquarium behind the conversation, and a setter. */
export function useChatBackdrop(): [boolean, (on: boolean) => void] {
  const on = useSyncExternalStore(subscribe, chatNow, () => true)
  return [on, (next) => write(CHAT_KEY, next ? '1' : '0')]
}
