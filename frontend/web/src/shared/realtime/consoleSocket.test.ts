import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { RefreshResult } from '@/shared/auth/refresh'
import { logger } from '@/shared/lib/logger'
import { backoffDelay, ConsoleSocket, MAX_FRAME_BYTES } from './consoleSocket'

class FakeSocket {
  static instances: FakeSocket[] = []
  readyState: number = WebSocket.CONNECTING
  sent: string[] = []
  onopen: (() => void) | null = null
  onmessage: ((e: { data: unknown }) => void) | null = null
  onclose: ((e: { code: number }) => void) | null = null
  onerror: (() => void) | null = null
  constructor(public url: string) {
    FakeSocket.instances.push(this)
  }
  send(data: string) {
    this.sent.push(data)
  }
  close(code = 1000) {
    this.readyState = WebSocket.CLOSED
    this.onclose?.({ code })
  }
  serverOpen() {
    this.readyState = WebSocket.OPEN
    this.onopen?.()
  }
  serverSend(frame: unknown) {
    this.onmessage?.({ data: JSON.stringify(frame) })
  }
  serverClose(code: number) {
    this.readyState = WebSocket.CLOSED
    this.onclose?.({ code })
  }
}

const make = (token: string | null = 'jwt-abc', refresh: () => Promise<RefreshResult> = async () => 'refreshed') =>
  new ConsoleSocket({
    url: 'ws://localhost/ws/emergency/console',
    getToken: () => token,
    refresh,
    WebSocketImpl: FakeSocket as unknown as new (url: string) => WebSocket,
    random: () => 1,
  })

beforeEach(() => {
  vi.useFakeTimers()
  FakeSocket.instances = []
})
afterEach(() => vi.useRealTimers())

describe('ConsoleSocket', () => {
  it('sends the auth frame first, without the token in the URL', () => {
    const s = make()
    s.connect()
    const ws = FakeSocket.instances[0]!
    expect(ws.url).not.toContain('jwt-abc')
    ws.serverOpen()
    expect(JSON.parse(ws.sent[0]!)).toEqual({ type: 'auth', token: 'jwt-abc' })
    expect(s.state).toBe('open')
  })

  it('dispatches typed frames to subscribers and supports unsubscribe', () => {
    const s = make()
    const handler = vi.fn()
    const off = s.on('alert.updated', handler)
    s.connect()
    const ws = FakeSocket.instances[0]!
    ws.serverOpen()
    ws.serverSend({ type: 'alert.updated', id: 'a1', status: 'ACKNOWLEDGED', branch: 'POLICE', priority: 'P2', handled_by: 'd1', seq: 3 })
    expect(handler).toHaveBeenCalledWith(expect.objectContaining({ id: 'a1', seq: 3 }))
    off()
    ws.serverSend({ type: 'alert.updated', id: 'a1', status: 'DISPATCHED', branch: 'POLICE', priority: 'P2', handled_by: 'd1', seq: 4 })
    expect(handler).toHaveBeenCalledTimes(1)
  })

  it('answers ping with pong', () => {
    const s = make()
    s.connect()
    const ws = FakeSocket.instances[0]!
    ws.serverOpen()
    ws.serverSend({ type: 'ping' })
    expect(JSON.parse(ws.sent.at(-1)!)).toEqual({ type: 'pong' })
  })

  it('reconnects with exponential back-off after an unexpected close', () => {
    const s = make()
    s.connect()
    FakeSocket.instances[0]!.serverClose(1006)
    expect(s.state).toBe('reconnecting')
    vi.advanceTimersByTime(499)
    expect(FakeSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeSocket.instances).toHaveLength(2)
    FakeSocket.instances[1]!.serverClose(1006)
    vi.advanceTimersByTime(1000)
    expect(FakeSocket.instances).toHaveLength(3)
  })

  it('gives up on a socket that does not open within 5 s', () => {
    const s = make()
    s.connect()
    vi.advanceTimersByTime(5000)
    expect(s.state).toBe('reconnecting')
  })

  it('4401: refreshes the token once, then reconnects at once', async () => {
    const refresh = vi.fn(async (): Promise<RefreshResult> => 'refreshed')
    const s = make('jwt-abc', refresh)
    s.connect()
    FakeSocket.instances[0]!.serverClose(4401)
    await vi.advanceTimersByTimeAsync(0)
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(FakeSocket.instances).toHaveLength(2)
    // A second 4401 before any frame arrived: the new token is rejected too → stop, no loop.
    FakeSocket.instances[1]!.serverClose(4401)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(FakeSocket.instances).toHaveLength(2)
    expect(s.state).toBe('closed')
  })

  it('4401 after a working session refreshes again (token expired later)', async () => {
    const refresh = vi.fn(async (): Promise<RefreshResult> => 'refreshed')
    const s = make('jwt-abc', refresh)
    s.connect()
    FakeSocket.instances[0]!.serverClose(4401)
    await vi.advanceTimersByTimeAsync(0)
    const ws = FakeSocket.instances[1]!
    ws.serverOpen()
    ws.serverSend({ type: 'ping' })
    ws.serverClose(4401)
    await vi.advanceTimersByTimeAsync(0)
    expect(refresh).toHaveBeenCalledTimes(2)
    expect(FakeSocket.instances).toHaveLength(3)
  })

  it('4401 with a rejected refresh stops; a network failure backs off', async () => {
    const rejected = make('jwt-abc', async () => 'rejected')
    rejected.connect()
    FakeSocket.instances[0]!.serverClose(4401)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
    expect(rejected.state).toBe('closed')

    FakeSocket.instances = []
    const offline = make('jwt-abc', async () => 'network')
    offline.connect()
    FakeSocket.instances[0]!.serverClose(4401)
    await vi.advanceTimersByTimeAsync(499)
    expect(FakeSocket.instances).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(FakeSocket.instances).toHaveLength(2)
  })

  it('4403 (role not allowed) never retries', async () => {
    const refresh = vi.fn(async (): Promise<RefreshResult> => 'refreshed')
    const s = make('jwt-abc', refresh)
    s.connect()
    FakeSocket.instances[0]!.serverClose(4403)
    await vi.advanceTimersByTimeAsync(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
    expect(refresh).not.toHaveBeenCalled()
    expect(s.state).toBe('closed')
  })

  it('1013 (busy, Redis down, JWKS not loaded) reconnects with back-off — not a logout', () => {
    const s = make()
    s.connect()
    FakeSocket.instances[0]!.serverClose(1013)
    expect(s.state).toBe('reconnecting')
    vi.advanceTimersByTime(500)
    expect(FakeSocket.instances).toHaveLength(2)
  })

  /** Opens the newest socket, lets `openMs` pass, closes it with 1013 and returns the wait before the next one. */
  function waitAfterRefusal(openMs: number): number {
    const ws = FakeSocket.instances.at(-1)!
    const count = FakeSocket.instances.length
    ws.serverOpen()
    vi.advanceTimersByTime(openMs)
    ws.serverClose(1013)
    let waited = 0
    while (FakeSocket.instances.length === count && waited < 60_000) {
      vi.advanceTimersByTime(100)
      waited += 100
    }
    return waited
  }

  it('repeated 1013 refusals right after the open back off up to the cap and never give up', () => {
    make().connect()
    const waits = Array.from({ length: 9 }, () => waitAfterRefusal(50))
    expect(waits).toEqual([500, 1000, 2000, 4000, 8000, 16_000, 30_000, 30_000, 30_000])
  })

  it('the back-off starts over only after the socket stayed open for 5 s', () => {
    make().connect()
    expect(waitAfterRefusal(50)).toBe(500)
    expect(waitAfterRefusal(50)).toBe(1000)
    expect(waitAfterRefusal(4900)).toBe(2000)
    expect(waitAfterRefusal(5000)).toBe(500)
  })

  it('runs onOpen after every (re)connect so the page reloads GET /active', () => {
    const s = make()
    const onOpen = vi.fn()
    s.onOpen(onOpen)
    s.connect()
    FakeSocket.instances[0]!.serverOpen()
    FakeSocket.instances[0]!.serverClose(1006)
    vi.advanceTimersByTime(500)
    FakeSocket.instances[1]!.serverOpen()
    expect(onOpen).toHaveBeenCalledTimes(2)
  })

  it('delivers every console frame type, incl. call frames and signal.back', () => {
    const s = make()
    const seen: string[] = []
    for (const type of ['alert.new', 'alert.updated', 'position', 'signal.lost', 'signal.back', 'call.updated',
      'call.answer', 'call.reject', 'call.ice', 'call.hangup'] as const) {
      s.on(type, (f) => seen.push(f.type))
    }
    s.connect()
    const ws = FakeSocket.instances[0]!
    ws.serverOpen()
    ws.serverSend({ type: 'signal.back', id: 'a1' })
    ws.serverSend({ type: 'call.answer', id: 'a1', call_id: 'c1', sdp: 'v=0' })
    ws.serverSend({ type: 'call.reject', id: 'a1', call_id: 'c1' })
    ws.serverSend({ type: 'call.ice', id: 'a1', call_id: 'c1', candidate: 'candidate:1' })
    ws.serverSend({ type: 'call.hangup', id: 'a1', call_id: 'c1', reason: 'NO_ANSWER' })
    ws.serverSend({ type: 'call.updated', id: 'a1', call_id: 'c1', status: 'RINGING' })
    expect(seen).toEqual(['signal.back', 'call.answer', 'call.reject', 'call.ice', 'call.hangup', 'call.updated'])
  })

  it('send(): only while open, refuses frames over 16 KB, never logs the frame', () => {
    const warn = vi.spyOn(logger, 'warn').mockImplementation(() => {})
    const s = make()
    const offer = { type: 'call.offer' as const, id: 'a1', call_id: 'c1', sdp: 'v=0 secret-sdp' }
    expect(s.send(offer)).toBe(false)
    s.connect()
    const ws = FakeSocket.instances[0]!
    ws.serverOpen()
    expect(s.send(offer)).toBe(true)
    expect(JSON.parse(ws.sent.at(-1)!)).toEqual(offer)
    const huge = { ...offer, sdp: 'x'.repeat(MAX_FRAME_BYTES) }
    expect(s.send(huge)).toBe(false)
    expect(ws.sent).toHaveLength(2) // auth + the one offer
    expect(JSON.stringify(warn.mock.calls)).not.toContain('sdp')
    expect(JSON.stringify(warn.mock.calls)).not.toContain('secret-sdp')
    warn.mockRestore()
  })

  it('does not connect without a token, and close() stops reconnects', () => {
    make(null).connect()
    expect(FakeSocket.instances).toHaveLength(0)
    const s = make()
    s.connect()
    s.close()
    vi.advanceTimersByTime(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('caps back-off at the maximum', () => {
    expect(backoffDelay(0, 500, 30_000, () => 1)).toBe(500)
    expect(backoffDelay(3, 500, 30_000, () => 1)).toBe(4000)
    expect(backoffDelay(20, 500, 30_000, () => 1)).toBe(30_000)
    expect(backoffDelay(20, 500, 30_000, () => 0)).toBe(15_000)
  })
})
