import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'

export type LiveMsg = {
  type: string
  asset_id?: number
  by?: number
  update?: string
  [k: string]: unknown
}

/**
 * The Book's live co-editing socket (WP18): soft locks per asset, pushed changes from other
 * members, and Yjs updates for Text boxes. Changes refresh the Book; `onCrdt` gets merges.
 */
export function useLive(bookId: number) {
  const qc = useQueryClient()
  const ws = useRef<WebSocket | null>(null)
  const [me, setMe] = useState<{ userId: number; role: string } | null>(null)
  const [locks, setLocks] = useState<Record<number, number>>({})
  const [refused, setRefused] = useState<{ assetId: number; by: number } | null>(null)
  const crdtListeners = useRef(new Set<(m: LiveMsg) => void>())

  useEffect(() => {
    let closed = false
    let retry = 0
    let timer = 0
    function connect() {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      const socket = new WebSocket(`${proto}://${location.host}/api/v1/books/${bookId}/live`)
      ws.current = socket
      socket.onmessage = (ev) => {
        const msg = JSON.parse(ev.data) as LiveMsg
        switch (msg.type) {
          case 'hello':
            setMe({ userId: Number(msg.user_id), role: String(msg.role) })
            setLocks(
              Object.fromEntries(
                Object.entries((msg.locks ?? {}) as Record<string, number>).map(([k, v]) => [
                  Number(k),
                  v,
                ]),
              ),
            )
            break
          case 'locked':
            setLocks((l) => ({ ...l, [msg.asset_id!]: msg.by! }))
            break
          case 'unlocked':
            setLocks((l) => {
              const next = { ...l }
              delete next[msg.asset_id!]
              return next
            })
            break
          case 'lock_refused':
            setRefused({ assetId: msg.asset_id!, by: msg.by! })
            break
          case 'asset_changed':
          case 'asset_added':
          case 'asset_trashed':
          case 'saved':
            void qc.invalidateQueries({ queryKey: ['book', bookId] })
            if (msg.asset_id) void qc.invalidateQueries({ queryKey: ['asset', msg.asset_id] })
            break
          case 'crdt_state':
          case 'crdt_update':
            crdtListeners.current.forEach((fn) => fn(msg))
            break
        }
      }
      socket.onopen = () => (retry = 0)
      socket.onclose = (ev) => {
        if (closed || ev.code === 4404) return
        retry = Math.min(retry + 1, 5)
        timer = window.setTimeout(connect, 1000 * retry)
      }
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(timer)
      ws.current?.close()
    }
  }, [bookId, qc])

  const send = useCallback((msg: LiveMsg) => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify(msg))
  }, [])

  const onCrdt = useCallback((fn: (m: LiveMsg) => void) => {
    crdtListeners.current.add(fn)
    return () => {
      crdtListeners.current.delete(fn)
    }
  }, [])

  return { me, locks, refused, clearRefused: () => setRefused(null), send, onCrdt }
}

export type Live = ReturnType<typeof useLive>
