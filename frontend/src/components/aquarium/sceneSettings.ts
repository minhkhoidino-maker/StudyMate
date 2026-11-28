import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useSyncExternalStore } from 'react'

import { useMe } from '../../api/hooks/auth'
import {
  studyPrefsKey,
  useStudyPrefs,
  useUpdateStudyPrefs,
  type StudyPreferences,
} from '../../api/hooks/settings'

/**
 * The aquarium's decorative layer, chosen in Settings (SET-07; frontend-design: Motion; WCAG 2.2.2).
 *   lively: scenes move a little, the penguin plays at page start and idles
 *   calm:   still scenes; the penguin plays at page start only
 *   off:    no scene band, no penguin actor
 * Plus whether the chat shows the aquarium behind the conversation.
 *
 * The level is stored on the account (StudyPreferences.aquarium_scene, schema v1.17), so it
 * follows the student to every device. This device keeps a copy as the fallback while the
 * preferences load and on signed-out pages (landing, sign-in). The chat switch has no account
 * field yet, so it stays on this device.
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

/** The current scene level and a setter (SET-07): the account's value, else this device's. */
export function useSceneLevel(): [SceneLevel, (level: SceneLevel) => void] {
  const local = useSyncExternalStore(subscribe, levelNow, () => 'lively' as SceneLevel)
  const signedIn = !!useMe().data
  const prefs = useStudyPrefs({ enabled: signedIn })
  const update = useUpdateStudyPrefs()
  const qc = useQueryClient()
  const account = signedIn ? prefs.data?.aquarium_scene : undefined
  const level = account ?? local
  useEffect(() => {
    // keep this device's copy in step with the account, for the next load and signed-out pages
    if (account && account !== levelNow()) write(LEVEL_KEY, account)
  }, [account])
  const set = (next: SceneLevel) => {
    write(LEVEL_KEY, next) // the fallback copy, and the change shows at once
    if (!signedIn) return
    qc.setQueryData<StudyPreferences>(studyPrefsKey, (old) =>
      old ? { ...old, aquarium_scene: next } : old,
    )
    update.mutate(
      { aquarium_scene: next },
      { onError: () => void qc.invalidateQueries({ queryKey: studyPrefsKey }) },
    )
  }
  return [level, set]
}

/** Whether the chat shows the aquarium behind the conversation, and a setter (SET-07). */
export function useChatBackdrop(): [boolean, (on: boolean) => void] {
  const on = useSyncExternalStore(subscribe, chatNow, () => true)
  return [on, (next) => write(CHAT_KEY, next ? '1' : '0')]
}
