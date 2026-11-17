import { useState } from 'react'

const KEY = 'studymate.practiceStopAt3'

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === '1'
  } catch {
    return false
  }
}

/**
 * Practice option "stop after 3 wrong answers" (EXM-23, formerly its own "Challenge" mode).
 * Returns the switch and the attempt mode a Practice button should start; the choice is
 * remembered on this device.
 */
export function usePracticeMode() {
  const [stopAt3, setStopAt3] = useState(read)
  function set(value: boolean) {
    setStopAt3(value)
    try {
      localStorage.setItem(KEY, value ? '1' : '0')
    } catch {
      // storage blocked: the choice lasts until the page closes
    }
  }
  return { stopAt3, setStopAt3: set, practiceMode: stopAt3 ? 'survival' : 'practice' } as const
}
