/**
 * Private page notes (LIB-12). Kept in this browser only, never sent to the server or the AI.
 * Key: "<fileId>:<page>" → note text.
 */
const KEY = 'studymate.notes'

export type PageNote = { fileId: number; page: number; text: string }

function all(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Record<string, string>
  } catch {
    return {}
  }
}

export function getNote(fileId: number, page: number): string {
  return all()[`${fileId}:${page}`] ?? ''
}

export function saveNote(fileId: number, page: number, text: string): void {
  const notes = all()
  if (text.trim()) notes[`${fileId}:${page}`] = text
  else delete notes[`${fileId}:${page}`]
  try {
    localStorage.setItem(KEY, JSON.stringify(notes))
  } catch {
    // storage blocked: the note is not kept
  }
}

/** Notes whose text contains every word of the query (case-insensitive). */
export function searchNotes(query: string): PageNote[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return []
  return Object.entries(all())
    .filter(([, text]) => words.every((w) => text.toLowerCase().includes(w)))
    .map(([key, text]) => {
      const [fileId, page] = key.split(':').map(Number)
      return { fileId, page, text }
    })
}
