import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { logger } from '@/shared/lib/logger'
import type { ClientCallFrame } from '@/shared/realtime/consoleSocket'
import { CallSession, type CallSessionOptions, type CallSessionState } from './callSession'
import { toIceServers } from './iceServers'

const OFFER_SDP = 'v=0 o=- 1 2 IN IP4 192.168.1.20 secret-offer'
const ANSWER_SDP = 'v=0 o=- 3 4 IN IP4 192.168.1.30 secret-answer'
const CANDIDATE = { candidate: 'candidate:1 1 udp 2122260223 192.168.1.20 50000 typ host', sdpMid: '0', sdpMLineIndex: 0 }

class FakeTrack {
  enabled = true
  stopped = false
  stop() {
    this.stopped = true
  }
}

class FakeStream {
  tracks = [new FakeTrack()]
  getTracks() {
    return this.tracks
  }
  getAudioTracks() {
    return this.tracks
  }
}

class FakePeer {
  static last: FakePeer | null = null
  config: RTCConfiguration
  connectionState: RTCPeerConnectionState = 'new'
  remoteDescription: RTCSessionDescriptionInit | null = null
  localDescription: RTCSessionDescriptionInit | null = null
  added: unknown[] = []
  candidates: RTCIceCandidateInit[] = []
  closed = false
  onicecandidate: ((e: { candidate: { toJSON(): RTCIceCandidateInit } | null }) => void) | null = null
  onconnectionstatechange: (() => void) | null = null
  ontrack: ((e: { streams: unknown[] }) => void) | null = null
  constructor(config: RTCConfiguration) {
    this.config = config
    FakePeer.last = this
  }
  addTrack(track: unknown) {
    this.added.push(track)
  }
  async createOffer() {
    return { type: 'offer' as const, sdp: OFFER_SDP }
  }
  async setLocalDescription(d: RTCSessionDescriptionInit) {
    this.localDescription = d
  }
  async setRemoteDescription(d: RTCSessionDescriptionInit) {
    this.remoteDescription = d
  }
  async addIceCandidate(c: RTCIceCandidateInit) {
    this.candidates.push(c)
  }
  close() {
    this.closed = true
  }
  // test helpers
  emitCandidate(c: RTCIceCandidateInit | null) {
    this.onicecandidate?.({ candidate: c ? { toJSON: () => c } : null })
  }
  setState(state: RTCPeerConnectionState) {
    this.connectionState = state
    this.onconnectionstatechange?.()
  }
}

const ALERT = '0b6a2c55-0000-4000-8000-000000000001'
const CALL = '9a8b0000-0000-4000-8000-0000000000c1'
const ACCEPTED = { call_id: CALL, status: 'QUEUED', ice_servers: [{ urls: 'stun:stun.l.google.com:19302' }] }

let sent: ClientCallFrame[]
let stream: FakeStream
let states: CallSessionState[]

function make(overrides: Partial<CallSessionOptions> = {}) {
  return new CallSession({
    alertId: ALERT,
    send: (frame) => {
      sent.push(frame)
      return true
    },
    getMedia: async () => stream as unknown as MediaStream,
    createPeer: (config) => new FakePeer(config) as unknown as RTCPeerConnection,
    onChange: (s) => states.push(s),
    ...overrides,
  })
}

const flush = () => new Promise((r) => setTimeout(r, 0))
const types = () => sent.map((f) => f.type)

beforeEach(() => {
  sent = []
  stream = new FakeStream()
  states = []
  FakePeer.last = null
})
afterEach(() => vi.restoreAllMocks())

describe('CallSession (R7, §19.8, ADR-011)', () => {
  it('asks for the mic first, then POSTs, then sends call.offer with the 202 ice_servers', async () => {
    const order: string[] = []
    const s = make({
      getMedia: async (c) => {
        order.push(`media:${JSON.stringify(c)}`)
        return stream as unknown as MediaStream
      },
    })
    await s.start(async () => {
      order.push('post')
      return ACCEPTED
    })
    expect(order).toEqual(['media:{"audio":true,"video":false}', 'post'])
    expect(FakePeer.last!.config.iceServers).toEqual([{ urls: 'stun:stun.l.google.com:19302' }])
    expect(FakePeer.last!.added).toEqual(stream.tracks)
    expect(sent[0]).toEqual({ type: 'call.offer', id: ALERT, call_id: CALL, sdp: OFFER_SDP })
    expect(s.state.phase).toBe('waiting')
    expect(s.state.callId).toBe(CALL)
  })

  it('mic denied: shows the help state and never POSTs', async () => {
    const post = vi.fn(async () => ACCEPTED)
    const s = make({
      getMedia: async () => {
        throw new DOMException('denied', 'NotAllowedError')
      },
    })
    await s.start(post)
    expect(post).not.toHaveBeenCalled()
    expect(s.state).toMatchObject({ phase: 'ended', error: 'mic_denied' })
    expect(sent).toEqual([])
  })

  it('POST fails (409/503): stops the mic tracks, sends nothing and surfaces the error', async () => {
    const problem = new Error('CALL_IN_PROGRESS')
    const s = make()
    await s.start(async () => {
      throw problem
    })
    expect(stream.tracks[0]!.stopped).toBe(true)
    expect(s.state).toMatchObject({ phase: 'ended', error: 'request_failed', requestError: problem })
    expect(sent).toEqual([])
  })

  it('sends each local candidate as call.ice and skips the end-of-candidates null', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    FakePeer.last!.emitCandidate(CANDIDATE)
    FakePeer.last!.emitCandidate(null)
    expect(sent.slice(1)).toEqual([{ type: 'call.ice', id: ALERT, call_id: CALL, candidate: CANDIDATE }])
  })

  it('queues inbound ICE until the answer is applied (object or bare string)', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    const peer = FakePeer.last!
    s.handleFrame({ type: 'call.ice', id: ALERT, call_id: CALL, candidate: CANDIDATE })
    s.handleFrame({ type: 'call.ice', id: ALERT, call_id: CALL, candidate: 'candidate:2 1 udp 1 10.0.0.2 9 typ host' })
    await flush()
    expect(peer.candidates).toEqual([])
    s.handleFrame({ type: 'call.answer', id: ALERT, call_id: CALL, sdp: ANSWER_SDP })
    await flush()
    expect(peer.remoteDescription).toEqual({ type: 'answer', sdp: ANSWER_SDP })
    expect(peer.candidates).toEqual([
      CANDIDATE,
      { candidate: 'candidate:2 1 udp 1 10.0.0.2 9 typ host', sdpMid: '0', sdpMLineIndex: 0 },
    ])
    // After the answer, candidates go straight in.
    s.handleFrame({ type: 'call.ice', id: ALERT, call_id: CALL, candidate: CANDIDATE })
    await flush()
    expect(peer.candidates).toHaveLength(3)
  })

  it('sends call.connected exactly once when the peer connects', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    FakePeer.last!.setState('connecting')
    FakePeer.last!.setState('connected')
    FakePeer.last!.setState('disconnected')
    FakePeer.last!.setState('connected')
    expect(types().filter((t) => t === 'call.connected')).toEqual(['call.connected'])
    expect(sent.at(-1)).toEqual({ type: 'call.connected', id: ALERT, call_id: CALL })
    expect(s.state.phase).toBe('connected')
  })

  it('ICE failure ends the call with call.hangup {reason: ICE_FAILED}', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    FakePeer.last!.setState('failed')
    expect(sent.at(-1)).toEqual({ type: 'call.hangup', id: ALERT, call_id: CALL, reason: 'ICE_FAILED' })
    expect(FakePeer.last!.closed).toBe(true)
    expect(stream.tracks[0]!.stopped).toBe(true)
    expect(s.state).toMatchObject({ phase: 'ended', error: 'ice_failed' })
  })

  it.each([
    ['call.reject', { type: 'call.reject', id: ALERT, call_id: CALL }],
    ['call.hangup (server end)', { type: 'call.hangup', id: ALERT, call_id: CALL, reason: 'ALERT_FINAL' }],
    ['terminal call.updated', { type: 'call.updated', id: ALERT, call_id: CALL, status: 'COMPLETED' }],
  ] as const)('%s closes the peer and stops the mic without sending', async (_name, frame) => {
    const s = make()
    await s.start(async () => ACCEPTED)
    const before = sent.length
    s.handleFrame(frame)
    expect(FakePeer.last!.closed).toBe(true)
    expect(stream.tracks[0]!.stopped).toBe(true)
    expect(sent).toHaveLength(before)
    expect(s.state.phase).toBe('ended')
  })

  it('Hang up sends call.hangup, closes the peer and stops the mic', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    s.hangup()
    expect(sent.at(-1)).toEqual({ type: 'call.hangup', id: ALERT, call_id: CALL })
    expect(FakePeer.last!.closed).toBe(true)
    expect(stream.tracks[0]!.stopped).toBe(true)
    s.hangup()
    expect(types().filter((t) => t === 'call.hangup')).toHaveLength(1)
  })

  it('hang up while the POST is in flight → call.hangup once the 202 names the call', async () => {
    let resolve!: (v: typeof ACCEPTED) => void
    const s = make()
    const started = s.start(() => new Promise((r) => (resolve = r)))
    await flush()
    s.hangup()
    resolve(ACCEPTED)
    await started
    expect(sent).toEqual([{ type: 'call.hangup', id: ALERT, call_id: CALL }])
    expect(FakePeer.last).toBeNull()
    expect(stream.tracks[0]!.stopped).toBe(true)
  })

  // Found in the live check (VOICE_PROVIDER=webrtc, citizen declines at once): the server's
  // call.updated / call.reject frames reached the socket before the POST's 202 did.
  const deferred = () => {
    let resolve!: (v: typeof ACCEPTED) => void
    const promise = new Promise<typeof ACCEPTED>((r) => (resolve = r))
    return { promise, resolve }
  }

  it('the call ends before the 202 arrives (decline, server hang-up): no peer, nothing sent, mic stopped', async () => {
    const post = deferred()
    const s = make()
    const started = s.start(() => post.promise)
    await flush()
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'QUEUED' })
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'RINGING' })
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'NO_ANSWER' })
    s.handleFrame({ type: 'call.reject', id: ALERT, call_id: CALL })
    post.resolve(ACCEPTED)
    await started
    expect(sent).toEqual([])
    expect(FakePeer.last).toBeNull()
    expect(stream.tracks[0]!.stopped).toBe(true)
    expect(s.state).toMatchObject({ phase: 'ended', callId: CALL, error: null })
  })

  it('non-terminal frames before the 202 do not stop the call', async () => {
    const post = deferred()
    const s = make()
    const started = s.start(() => post.promise)
    await flush()
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'QUEUED' })
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'RINGING' })
    post.resolve(ACCEPTED)
    await started
    expect(types()).toEqual(['call.offer'])
    expect(s.state.phase).toBe('waiting')
  })

  it('an early terminal frame of an older call on the same alert does not end the new call', async () => {
    const post = deferred()
    const s = make()
    const started = s.start(() => post.promise)
    await flush()
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: 'older-call', status: 'NO_ANSWER' })
    post.resolve(ACCEPTED)
    await started
    expect(types()).toEqual(['call.offer'])
    expect(s.state.phase).toBe('waiting')
  })

  it('a refused call.offer (> 16 KB or socket down) ends the call with call.hangup', async () => {
    const frames: ClientCallFrame[] = []
    const s = make({
      send: (f) => {
        frames.push(f)
        return f.type !== 'call.offer'
      },
    })
    await s.start(async () => ACCEPTED)
    expect(frames.map((f) => f.type)).toEqual(['call.offer', 'call.hangup'])
    expect(s.state).toMatchObject({ phase: 'ended', error: 'send_failed' })
    expect(stream.tracks[0]!.stopped).toBe(true)
  })

  it('a refused call.ice ends the call with call.hangup', async () => {
    const frames: ClientCallFrame[] = []
    const s = make({
      send: (f) => {
        frames.push(f)
        return f.type !== 'call.ice'
      },
    })
    await s.start(async () => ACCEPTED)
    FakePeer.last!.emitCandidate(CANDIDATE)
    expect(frames.map((f) => f.type)).toEqual(['call.offer', 'call.ice', 'call.hangup'])
    expect(s.state).toMatchObject({ phase: 'ended', error: 'send_failed' })
  })

  it('peer setup failure after the 202 still hangs up (backup path)', async () => {
    const s = make({
      createPeer: () => {
        throw new Error('no WebRTC')
      },
    })
    await s.start(async () => ACCEPTED)
    expect(sent).toEqual([{ type: 'call.hangup', id: ALERT, call_id: CALL }])
    expect(s.state).toMatchObject({ phase: 'ended', error: 'setup_failed' })
    expect(stream.tracks[0]!.stopped).toBe(true)
  })

  it('ignores frames for another alert or call id', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    s.handleFrame({ type: 'call.hangup', id: ALERT, call_id: 'other-call' })
    s.handleFrame({ type: 'call.reject', id: 'other-alert', call_id: CALL })
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: 'other-call', status: 'COMPLETED' })
    expect(s.state.phase).toBe('waiting')
    expect(FakePeer.last!.closed).toBe(false)
  })

  it('mute toggles the mic track without ending the call', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    s.setMuted(true)
    expect(stream.tracks[0]!.enabled).toBe(false)
    expect(s.state.muted).toBe(true)
    s.setMuted(false)
    expect(stream.tracks[0]!.enabled).toBe(true)
  })

  it('fake provider: no answer ever arrives; non-terminal call.updated keeps it open, COMPLETED ends it', async () => {
    const s = make()
    await s.start(async () => ACCEPTED)
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'RINGING' })
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'IN_PROGRESS' })
    expect(s.state.phase).toBe('waiting')
    expect(stream.tracks[0]!.stopped).toBe(false)
    s.handleFrame({ type: 'call.updated', id: ALERT, call_id: CALL, status: 'COMPLETED' })
    expect(s.state.phase).toBe('ended')
    expect(stream.tracks[0]!.stopped).toBe(true)
    expect(types()).toEqual(['call.offer'])
  })

  it('never passes SDP or ICE candidates to the logger', async () => {
    const spies = (['debug', 'info', 'warn', 'error'] as const).map((l) =>
      vi.spyOn(logger, l).mockImplementation(() => {}),
    )
    const s = make()
    await s.start(async () => ACCEPTED)
    FakePeer.last!.emitCandidate(CANDIDATE)
    s.handleFrame({ type: 'call.ice', id: ALERT, call_id: CALL, candidate: CANDIDATE })
    s.handleFrame({ type: 'call.answer', id: ALERT, call_id: CALL, sdp: ANSWER_SDP })
    await flush()
    FakePeer.last!.setState('failed')
    const logged = JSON.stringify(spies.flatMap((spy) => spy.mock.calls))
    expect(logged).not.toContain('secret-offer')
    expect(logged).not.toContain('secret-answer')
    expect(logged).not.toContain('192.168.1.20')
    expect(logged).not.toContain('candidate:')
    expect(spies.some((spy) => spy.mock.calls.length > 0)).toBe(true)
  })
})

describe('toIceServers', () => {
  it('keeps valid entries and drops malformed ones', () => {
    expect(
      toIceServers([
        { urls: 'stun:a:1' },
        { urls: ['turn:b:3478'], username: 'u', credential: 'c' },
        { urls: 3 },
        null,
        { nope: true },
      ]),
    ).toEqual([{ urls: 'stun:a:1' }, { urls: ['turn:b:3478'], username: 'u', credential: 'c' }])
  })
})
