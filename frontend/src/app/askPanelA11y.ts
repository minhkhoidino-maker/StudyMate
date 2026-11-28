import { useEffect, type KeyboardEvent, type RefObject } from 'react'

const FOCUSABLE =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** True when the element is not inside a hidden, inert, aria-hidden or display:none ancestor. */
function isVisible(el: HTMLElement): boolean {
  if (el.closest('[hidden], [inert], [aria-hidden="true"]')) return false
  for (let node: HTMLElement | null = el; node; node = node.parentElement) {
    if (getComputedStyle(node).display === 'none') return false
  }
  return true
}

/** Tabbable elements inside a container, in DOM order; skips hidden panels (CHT-17). */
export function tabbables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (el) => el.getAttribute('tabindex') !== '-1' && isVisible(el),
  )
}

/** Tab / Shift+Tab wrap inside the dialog instead of leaving it (CHT-17). */
export function trapTab(e: KeyboardEvent<HTMLElement>) {
  if (e.key !== 'Tab') return
  const root = e.currentTarget
  const items = tabbables(root)
  if (items.length === 0) {
    e.preventDefault()
    return
  }
  const first = items[0]
  const last = items[items.length - 1]
  const active = document.activeElement
  if (e.shiftKey && (active === first || active === root)) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && active === last) {
    e.preventDefault()
    first.focus()
  } else if (!root.contains(active)) {
    e.preventDefault()
    first.focus()
  }
}

/** While `open`: focus moves into the dialog (composer first), and on close goes back to
 *  whatever had focus before, normally the button that opened it (CHT-17). */
export function useDialogFocus(open: boolean, ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (!open) return
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const root = ref.current
    if (root) {
      const items = tabbables(root)
      const target = items.find((el) => el.tagName === 'TEXTAREA') ?? items[0]
      ;(target ?? root).focus({ preventScroll: true })
    }
    return () => {
      if (opener?.isConnected) opener.focus({ preventScroll: true })
    }
  }, [open, ref])
}

/** WAI-ARIA tabs keys: Left/Right wrap, Home/End jump. Selection follows focus (CHT-17). */
export function tabListKeys<T extends string>(
  e: KeyboardEvent<HTMLElement>,
  tabs: readonly T[],
  current: T,
  select: (tab: T) => void,
  idOf: (tab: T) => string,
) {
  const i = tabs.indexOf(current)
  let next: number
  if (e.key === 'ArrowRight') next = (i + 1) % tabs.length
  else if (e.key === 'ArrowLeft') next = (i - 1 + tabs.length) % tabs.length
  else if (e.key === 'Home') next = 0
  else if (e.key === 'End') next = tabs.length - 1
  else return
  e.preventDefault()
  select(tabs[next])
  document.getElementById(idOf(tabs[next]))?.focus()
}
