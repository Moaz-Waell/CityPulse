import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { backoffDelay, ConsoleSocket } from './consoleSocket'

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

const make = (token: string | null = 'jwt-abc') =>
  new ConsoleSocket({
    url: 'ws://localhost/ws/emergency/console',
    getToken: () => token,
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

  it('does not reconnect after an auth rejection (4401)', () => {
    const s = make()
    s.connect()
    FakeSocket.instances[0]!.serverClose(4401)
    vi.advanceTimersByTime(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
    expect(s.state).toBe('closed')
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
