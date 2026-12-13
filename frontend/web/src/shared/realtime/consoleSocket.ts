import { refreshTokens, type RefreshResult } from '@/shared/auth/refresh'
import { logger } from '@/shared/lib/logger'

/**
 * Dispatcher feed client for `/ws/emergency/console` (SAD Table 4.7, architecture §19.8,
 * P4-02 report §10, ADR-011 call frames).
 * - First frame after open is `{"type":"auth","token":…}`; the server closes with 4408 if it
 *   does not arrive within 5 s, so the client sends it immediately and also gives up on a
 *   connection that has not opened within `authTimeoutMs`.
 * - Close codes: 4401 → refresh the tokens once, then reconnect (a second 4401 before any open
 *   stops); 4403 → stop (role not allowed); everything else (1001, 1013, 4408, 1006 …) →
 *   reconnect with exponential back-off + jitter. 1013 is "busy", never a logout.
 * - The server accepts the socket before it can refuse it (1013 after auth while its dispatch feed
 *   is down), so "open" is not success yet: the back-off starts over only after `STABLE_OPEN_MS`.
 * - There is no `ready` frame on this channel: `onOpen` subscribers reload `GET /active`.
 * - Answers `ping` with `pong`. Token never goes in the URL (D6-5) and is never logged; frames
 *   are never logged either (call frames carry SDP / ICE candidates).
 */
export interface LatLngFrame {
  lat: number
  lng: number
}

/** ICE candidate as sent by `RTCIceCandidate.toJSON()`; the app may send a bare string (P4-02 §10). */
export type IceCandidatePayload = RTCIceCandidateInit | string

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
    /** Sent by the backend (P4-01 architect decision), not yet in SAD Table 4.7. */
    sub_type: string | null
    priority: string
    handled_by: string | null
    seq: number
  }
  position: { type: 'position'; id: string; lat: number; lng: number; acc: number | null; ts: string }
  'signal.lost': { type: 'signal.lost'; id: string; last_ts: string | null }
  'signal.back': { type: 'signal.back'; id: string }
  'call.updated': { type: 'call.updated'; id: string; call_id: string | null; status: string | null }
  /** The next four reach only the calling dispatcher's sockets (`console_to`, §19.8). */
  'call.answer': { type: 'call.answer'; id: string; call_id: string; sdp: string }
  'call.reject': { type: 'call.reject'; id: string; call_id: string }
  'call.ice': { type: 'call.ice'; id: string; call_id: string; candidate: IceCandidatePayload }
  'call.hangup': { type: 'call.hangup'; id: string; call_id: string; reason?: string }
  ping: { type: 'ping' }
  pong: { type: 'pong' }
}
export type ServerFrameType = keyof ServerFrames
export type ServerFrame = ServerFrames[ServerFrameType]

/** Console → server call frames (§19.8). `id` = the alert id (a UUID, or the server drops it). */
export type ClientCallFrame =
  | { type: 'call.offer'; id: string; call_id: string; sdp: string }
  | { type: 'call.ice'; id: string; call_id: string; candidate: RTCIceCandidateInit }
  | { type: 'call.hangup'; id: string; call_id: string; reason?: string }
  | { type: 'call.connected'; id: string; call_id: string }

export type ConnectionState = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'closed'

/** Server closed for the role: never retry (P4-02 §10). */
export const FORBIDDEN_CLOSE_CODE = 4403
/** Bad or expired token: refresh, then reconnect. */
export const TOKEN_CLOSE_CODE = 4401
/** Text frames above this many UTF-8 bytes make the server close with 1009 (§19.8). */
export const MAX_FRAME_BYTES = 16 * 1024

type WebSocketCtor = new (url: string) => WebSocket

export interface ConsoleSocketOptions {
  url: string
  getToken: () => string | null
  authTimeoutMs?: number
  initialBackoffMs?: number
  maxBackoffMs?: number
  /** Token refresh after a 4401 close (defaults to the shared single-flight refresh). */
  refresh?: () => Promise<RefreshResult>
  /** Injected in tests. */
  WebSocketImpl?: WebSocketCtor
  random?: () => number
  onStateChange?: (state: ConnectionState) => void
}

type Handler<T extends ServerFrameType> = (frame: ServerFrames[T]) => void

const encoder = new TextEncoder()

export function frameBytes(text: string): number {
  return encoder.encode(text).length
}

export function backoffDelay(attempt: number, initialMs: number, maxMs: number, random: () => number): number {
  const exp = Math.min(maxMs, initialMs * 2 ** attempt)
  return Math.round(exp / 2 + (random() * exp) / 2)
}

/** A socket open this long was really accepted: the next reconnect starts at the first back-off step. */
export const STABLE_OPEN_MS = 5000

export class ConsoleSocket {
  private ws: WebSocket | null = null
  private readonly handlers = new Map<ServerFrameType, Set<(frame: ServerFrame) => void>>()
  private readonly openHandlers = new Set<() => void>()
  private attempt = 0
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private openTimer: ReturnType<typeof setTimeout> | null = null
  private stableTimer: ReturnType<typeof setTimeout> | null = null
  private stopped = true
  /** True after a 4401-triggered refresh until a socket opens again (prevents a refresh loop). */
  private refreshedSinceOpen = false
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
      refresh: refreshTokens,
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

  /** Runs after every (re)connect, once the auth frame is sent. Returns an unsubscribe function. */
  onOpen(handler: () => void): () => void {
    this.openHandlers.add(handler)
    return () => this.openHandlers.delete(handler)
  }

  /**
   * Sends one call frame. Returns false (and sends nothing) when the socket is not open or the
   * frame is over 16 KB; the caller must then end the call. The frame itself is never logged.
   */
  send(frame: ClientCallFrame): boolean {
    const ws = this.ws
    if (!ws || ws.readyState !== WebSocket.OPEN || this._state !== 'open') {
      logger.warn('console socket: frame not sent, socket not open', { frame_type: frame.type })
      return false
    }
    const text = JSON.stringify(frame)
    if (frameBytes(text) > MAX_FRAME_BYTES) {
      logger.warn('console socket: frame over 16 KB not sent', { frame_type: frame.type })
      return false
    }
    ws.send(text)
    return true
  }

  connect(): void {
    this.stopped = false
    this.open()
  }

  close(): void {
    this.stopped = true
    this.clearTimers()
    const ws = this.ws
    this.ws = null
    ws?.close(1000)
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
      this.stableTimer = setTimeout(() => {
        this.attempt = 0
      }, STABLE_OPEN_MS)
      this.setState('open')
      this.openHandlers.forEach((h) => h())
    }
    ws.onmessage = (event: MessageEvent) => this.handleMessage(event.data)
    ws.onclose = (event: CloseEvent) => {
      if (this.ws === ws) this.handleClose(event.code)
    }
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
    // A frame that reached the client means the token was accepted.
    this.refreshedSinceOpen = false
    this.handlers.get(frame.type)?.forEach((h) => h(frame))
  }

  private handleClose(code: number): void {
    this.clearTimers()
    this.ws = null
    if (this.stopped) return
    if (code === FORBIDDEN_CLOSE_CODE) {
      logger.warn('console socket: closed by server, role not allowed', { code })
      this.stop()
      return
    }
    if (code === TOKEN_CLOSE_CODE) {
      if (this.refreshedSinceOpen) {
        logger.warn('console socket: token rejected again after a refresh', { code })
        this.stop()
        return
      }
      this.refreshedSinceOpen = true
      this.setState('reconnecting')
      void this.opts.refresh().then((result) => {
        if (this.stopped) return
        if (result === 'rejected') {
          logger.warn('console socket: token refresh rejected', { code })
          this.stop()
        } else if (result === 'refreshed') {
          this.open()
        } else {
          this.scheduleReconnect()
        }
      })
      return
    }
    this.scheduleReconnect()
  }

  private scheduleReconnect(): void {
    const delay = backoffDelay(this.attempt, this.opts.initialBackoffMs, this.opts.maxBackoffMs, this.opts.random)
    this.attempt += 1
    this.setState('reconnecting')
    this.reconnectTimer = setTimeout(() => this.open(), delay)
  }

  private stop(): void {
    this.stopped = true
    this.setState('closed')
  }

  private clearTimers(): void {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer)
    if (this.openTimer) clearTimeout(this.openTimer)
    if (this.stableTimer) clearTimeout(this.stableTimer)
    this.reconnectTimer = null
    this.openTimer = null
    this.stableTimer = null
  }

  private setState(state: ConnectionState): void {
    this._state = state
    this.opts.onStateChange?.(state)
  }
}
