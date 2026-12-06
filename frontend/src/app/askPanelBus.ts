export type AskPanelRequest = {
  fileId?: number | null
}

type Listener = (req: AskPanelRequest) => void

const listeners = new Set<Listener>()

/** Open the floating Ask StudyMate side panel from any page, optionally pre-attaching a file. */
export function openAskPanel(req: AskPanelRequest = {}) {
  for (const listener of listeners) listener(req)
}

/** Subscribe to programmatic Ask StudyMate open requests (used by AppShell). */
export function subscribeAskPanel(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}
