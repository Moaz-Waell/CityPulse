import { logger } from '@/shared/lib/logger'

/**
 * Dispatcher feed client for `/ws/emergency/console` (SAD Table 4.7, ADR-011 `call.updated`).
 * - First frame after open is `{"type":"auth","token":…}`; the server closes with 4408 if it
 *   does not arrive within 5 s, so the client sends it immediately and also gives up on a
 *   connection that has not opened within `authTimeoutMs`.
 * - Reconnects with exponential back-off + jitter, except after auth failures (4401/4403).
 * - Answers `ping` with `pong`. Token never goes in the URL (D6-5) and is never logged.
 * Skeleton only: wiring to a live server and the seq-aware store come with P3-04.
 */
export interface LatLngFrame {
  lat: number
  lng: number
}

export interface ServerFrames {
  'alert.new': {
    type: 'alert.new'
    alert: {
      id: string
      branch: string
      sub_type: string | null
      priority: string
      status: string
      location: LatLngFrame
      reporter_kyc_status: string
      created_at: string
    }
  }
  'alert.updated': {
    type: 'alert.updated'
    id: string
    status: string
    branch: string
    priority: string
    handled_by: string | null
    seq: number
  }
  position: { type: 'position'; id: string; lat: number; lng: number; acc: number; ts: string }
  'signal.lost': { type: 'signal.lost'; id: string; last_ts: string }
  'signal.back': { type: 'signal.back'; id: string }
  'call.updated': { type: 'call.updated'; id: string; call_id: string; status: string }
  ping: { type: 'ping' }
  pong: { type: 'pong' }
}
export type ServerFrameType = keyof ServerFrames
export type ServerFrame = ServerFrames[ServerFrameType]

export type ConnectionState = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'closed'

/** Close codes that mean "do not reconnect with the same token". */
export const AUTH_CLOSE_CODES: ReadonlySet<number> = new Set([4401, 4403])
export const MAX_FRAME_BYTES = 16 * 1024

type WebSocketCtor = new (url: string) => WebSocket

export interface ConsoleSocketOptions {
  url: string
  getToken: () => string | null
  authTimeoutMs?: number
  initialBackoffMs?: number
  maxBackoffMs?: number
  /** Injected in tests. */
  WebSocketImpl?: WebSocketCtor
  random?: () => number
  onStateChange?: (state: ConnectionState) => void
}

type Handler<T extends ServerFrameType> = (frame: ServerFrames[T]) => void

export function backoffDelay(attempt: number, initialMs: number, maxMs: number, random: () => number): number {
  const exp = Math.min(maxMs, initialMs * 2 ** attempt)
  return Math.round(exp / 2 + (random() * exp) / 2)
}

export class ConsoleSocket {
  private ws: WebSocket | null = null
  private readonly handlers = new Map<ServerFrameType, Set<(frame: ServerFrame) => void>>()
  private attempt = 0
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private openTimer: ReturnType<typeof setTimeout> | null = null
  private stopped = true
  private _state: ConnectionState = 'idle'
  private readonly opts: Required<Omit<ConsoleSocketOptions, 'onStateChange'>> &
    Pick<ConsoleSocketOptions, 'onStateChange'>

  constructor(options: ConsoleSocketOptions) {
    this.opts = {
      authTimeoutMs: 5000,
      initialBackoffMs: 500,
      maxBackoffMs: 30_000,
      WebSocketImpl: globalThis.WebSocket,
      random: Math.random,
      ...options,
    }
  }

  get state(): ConnectionState {
    return this._state
  }

  /** Subscribe to one frame type. Returns an unsubscribe function. */
  on<T extends ServerFrameType>(type: T, handler: Handler<T>): () => void {
    let set = this.handlers.get(type)
    if (!set) {
      set = new Set()
      this.handlers.set(type, set)
    }
    const h = handler as (frame: ServerFrame) => void
    set.add(h)
    return () => set.delete(h)
  }

  connect(): void {
    this.stopped = false
    this.open()
  }

  close(): void {
    this.stopped = true
    this.clearTimers()
    this.ws?.close(1000)
    this.ws = null
    this.setState('closed')
  }

  private open(): void {
    const token = this.opts.getToken()
    if (!token) {
      logger.warn('console socket: no session token, not connecting')
      this.setState('closed')
      return
    }
    this.setState(this.attempt === 0 ? 'connecting' : 'reconnecting')
    const ws = new this.opts.WebSocketImpl(this.opts.url)
    this.ws = ws

    this.openTimer = setTimeout(() => {
      // Not open within the auth window: drop it and retry.
      if (ws.readyState !== WebSocket.OPEN) ws.close()
    }, this.opts.authTimeoutMs)

    ws.onopen = () => {
      if (this.openTimer) clearTimeout(this.openTimer)
      const current = this.opts.getToken()
      if (!current) {
        ws.close(1000)
        return
      }
      ws.send(JSON.stringify({ type: 'auth', token: current }))
      this.attempt = 0
      this.setState('open')
    }
    ws.onmessage = (event: MessageEvent) => this.handleMessage(event.data)
    ws.onclose = (event: CloseEvent) => this.handleClose(event.code)
    ws.onerror = () => logger.warn('console socket: transport error')
  }

  private handleMessage(data: unknown): void {
    if (typeof data !== 'string' || data.length > MAX_FRAME_BYTES) return
    let frame: ServerFrame
    try {
      frame = JSON.parse(data) as ServerFrame
    } catch {
      logger.warn('console socket: dropped non-JSON frame')
      return
    }
    if (!frame || typeof frame.type !== 'string') return
    if (frame.type === 'ping') this.ws?.send(JSON.stringify({ type: 'pong' }))
    this.handlers.get(frame.type)?.forEach((h) => h(frame))
  }

  private handleClose(code: number): void {
    this.clearTimers()
    this.ws = null
    if (this.stopped) return
    if (AUTH_CLOSE_CODES.has(code)) {
      logger.warn('console socket: closed by server, auth rejected', { code })
      this.stopped = true
      this.setState('closed')
      return
    }
    const delay = backoffDelay(this.attempt, this.opts.initialBackoffMs, this.opts.maxBackoffMs, this.opts.random)
    this.attempt += 1
    this.setState('reconnecting')
    this.reconnectTimer = setTimeout(() => this.open(), delay)
  }

  private clearTimers(): void {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer)
    if (this.openTimer) clearTimeout(this.openTimer)
    this.reconnectTimer = null
    this.openTimer = null
  }

  private setState(state: ConnectionState): void {
    this._state = state
    this.opts.onStateChange?.(state)
  }
}
