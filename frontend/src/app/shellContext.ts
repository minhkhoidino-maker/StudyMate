import { createContext, useContext, useEffect, type ReactNode } from 'react'

export type Toast = { id: number; text: string; star?: boolean }

export type ShellApi = {
  /** Show a short message under the header (the prototype's toast). */
  toast: (text: string, opts?: { star?: boolean }) => void
  /** The current page's settings panel, shown in the right-hand drawer (Q4: settings per page). */
  setPageSettings: (panel: { title: string; body: ReactNode } | null) => void
  /** Open the Butler with a command typed in (suggestions, "Ask Butler" buttons). */
  askButler: (text: string) => void
}

export const ShellContext = createContext<ShellApi>({
  toast: () => {},
  setPageSettings: () => {},
  askButler: () => {},
})

export function useShell(): ShellApi {
  return useContext(ShellContext)
}

/** Register this page's settings panel while the page is open. */
export function usePageSettings(title: string, body: ReactNode, deps: unknown[] = []) {
  const { setPageSettings } = useShell()
  useEffect(() => {
    setPageSettings({ title, body })
    return () => setPageSettings(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [title, ...deps])
}
