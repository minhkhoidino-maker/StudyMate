import { useCallback, useEffect, useRef } from 'react'
import * as Y from 'yjs'

import type { Live } from './useLive'

const TEXT_KEY = 'markdown' // same key as src/books/live.py

function toB64(bytes: Uint8Array): string {
  let s = ''
  for (const b of bytes) s += String.fromCharCode(b)
  return btoa(s)
}
function fromB64(text: string): Uint8Array {
  const s = atob(text)
  const out = new Uint8Array(s.length)
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i)
  return out
}

/**
 * Live merge of a Text box between members of a shared Book (WP18 step 2): local edits become
 * Yjs updates sent over the Book's socket; other members' updates are merged and shown. The
 * server (pycrdt) keeps the merged text and saves it as a normal asset version.
 */
export function useTextMerge(
  live: Live,
  assetId: number,
  enabled: boolean,
  onRemote: (text: string) => void,
) {
  const doc = useRef<Y.Doc | null>(null)
  const remote = useRef(onRemote)
  remote.current = onRemote

  useEffect(() => {
    if (!enabled) return
    const d = new Y.Doc()
    doc.current = d
    const text = d.getText(TEXT_KEY)
    const onUpdate = (update: Uint8Array, origin: unknown) => {
      if (origin !== 'remote')
        live.send({ type: 'crdt_update', asset_id: assetId, update: toB64(update) })
    }
    d.on('update', onUpdate)
    const off = live.onCrdt((m) => {
      if (m.asset_id !== assetId || !m.update) return
      if (m.type === 'crdt_update' && m.by === live.me?.userId) return
      Y.applyUpdate(d, fromB64(m.update), 'remote')
      remote.current(text.toString())
    })
    live.send({ type: 'crdt_sync', asset_id: assetId })
    return () => {
      off()
      d.off('update', onUpdate)
      live.send({ type: 'crdt_save', asset_id: assetId })
      d.destroy()
      doc.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assetId, enabled])

  /** Turn the textarea's new value into one Yjs change (common prefix and suffix kept). */
  const edit = useCallback((next: string) => {
    const d = doc.current
    if (!d) return
    const text = d.getText(TEXT_KEY)
    const prev = text.toString()
    if (prev === next) return
    let start = 0
    while (start < prev.length && start < next.length && prev[start] === next[start]) start++
    let endPrev = prev.length
    let endNext = next.length
    while (endPrev > start && endNext > start && prev[endPrev - 1] === next[endNext - 1]) {
      endPrev--
      endNext--
    }
    d.transact(() => {
      if (endPrev > start) text.delete(start, endPrev - start)
      if (endNext > start) text.insert(start, next.slice(start, endNext))
    })
  }, [])

  return { edit }
}
