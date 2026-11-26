import type { components } from './schema'

/** Shortcut to a generated backend model: `Model<'Task'>`. Never hand-write API types. */
export type Model<Name extends keyof components['schemas']> = components['schemas'][Name]

/** The error shape every endpoint returns (docs/api.md "Errors"). */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown

  constructor(status: number, code: string, message: string, details: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

const BASE = '/api/v1'

/** The only place that calls fetch. Components use the hooks in api/hooks/*. */
export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; form?: FormData } = {},
): Promise<T> {
  const init: RequestInit = { method: options.method ?? 'GET', credentials: 'include' }
  if (options.form) {
    init.body = options.form
  } else if (options.body !== undefined) {
    init.body = JSON.stringify(options.body)
    init.headers = { 'Content-Type': 'application/json' }
  }

  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, init)
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server', null)
  }
  if (res.status === 204) return undefined as T

  const data: unknown = await res.json().catch(() => null)
  if (!res.ok) {
    const err = (data as { error?: { code: string; message: string; details: unknown } })?.error
    throw new ApiError(
      res.status,
      err?.code ?? 'UNKNOWN',
      err?.message ?? res.statusText,
      err?.details,
    )
  }
  return data as T
}

/** POST a body and read the Server-Sent Events of the reply, one JSON object per `data:` line
 *  (CHT-01 chat stream, ADR 0014). Errors before the stream starts are thrown as ApiError. */
export async function apiStream<E>(
  path: string,
  body: unknown,
  onEvent: (event: E) => void,
): Promise<void> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server', null)
  }
  if (!res.ok || !res.body) {
    const data: unknown = await res.json().catch(() => null)
    const err = (data as { error?: { code: string; message: string; details: unknown } })?.error
    throw new ApiError(
      res.status,
      err?.code ?? 'UNKNOWN',
      err?.message ?? res.statusText,
      err?.details,
    )
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    let chunk: ReadableStreamReadResult<string>
    try {
      chunk = await reader.read()
    } catch {
      throw new ApiError(0, 'NETWORK_ERROR', 'The connection was interrupted', null)
    }
    if (chunk.done) break
    buffer += chunk.value
    let end: number
    while ((end = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, end)
      buffer = buffer.slice(end + 2)
      for (const line of block.split('\n')) {
        if (line.startsWith('data:')) onEvent(JSON.parse(line.slice(5)) as E)
      }
    }
  }
}
