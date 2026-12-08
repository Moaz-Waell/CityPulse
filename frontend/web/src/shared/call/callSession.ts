import { logger } from '@/shared/lib/logger'
import type { ClientCallFrame, IceCandidatePayload, ServerFrames } from '@/shared/realtime/consoleSocket'
import { toIceServers } from './iceServers'

/**
 * Dispatcher side of the FR-13 in-browser call (ADR-011, architecture §19.8, P4-03 report §10).
 *
 * Order: mic (`getUserMedia({audio:true})`) → POST /{id}/call → `202 {call_id, ice_servers}` →
 * `RTCPeerConnection({iceServers})` → offer → `call.offer {id, call_id, sdp}` → trickle ICE both
 * ways (inbound candidates wait for the answer) → `call.connected` once on `connectionState ===
 * 'connected'`. `call.reject`, `call.hangup` (incl. the server's CITIZEN_OFFLINE / NO_ANSWER /
 * ALERT_FINAL) and a terminal `call.updated` close the peer and stop the mic. ICE failure →
 * `call.hangup {reason: "ICE_FAILED"}`. A frame the socket refuses ends the call with a hangup.
 *
 * The status the dispatcher sees comes from `call.updated` (the store), not from this class:
 * with `VOICE_PROVIDER=fake` no answer ever arrives and the call still shows RINGING → IN_PROGRESS
 * → COMPLETED. SDP and candidates are never logged (they contain IP addresses).
 */
export type CallPhase = 'idle' | 'acquiring' | 'requesting' | 'offering' | 'waiting' | 'connected' | 'ended'

export type CallError = 'mic_denied' | 'request_failed' | 'setup_failed' | 'send_failed' | 'ice_failed'

export interface CallSessionState {
  phase: CallPhase
  callId: string | null
  muted: boolean
  error: CallError | null
  /** The POST's error (a ProblemError) when `error === 'request_failed'`. */
  requestError: unknown
}

export interface CallAccepted {
  call_id: string
  ice_servers: unknown
}

/** Frames this session reacts to (all carry the alert `id`). */
export type CallInboundFrame =
  | ServerFrames['call.answer']
  | ServerFrames['call.reject']
  | ServerFrames['call.ice']
  | ServerFrames['call.hangup']
  | ServerFrames['call.updated']

export interface CallSessionOptions {
  alertId: string
  /** Sends a frame on the console socket; false = not sent (socket down or > 16 KB). */
  send: (frame: ClientCallFrame) => boolean
  getMedia?: (constraints: MediaStreamConstraints) => Promise<MediaStream>
  createPeer?: (config: RTCConfiguration) => RTCPeerConnection
  /** Receives the citizen's audio (null when the call ends). */
  onRemoteStream?: (stream: MediaStream | null) => void
  onChange?: (state: CallSessionState) => void
}

/** Statuses after which the call is over (§19.8). */
const TERMINAL = new Set(['COMPLETED', 'NO_ANSWER', 'FAILED'])

const defaultGetMedia = (c: MediaStreamConstraints) => navigator.mediaDevices.getUserMedia(c)
/** Only status frames can precede the 202 (no offer was sent yet), so a few are plenty. */
const MAX_EARLY_FRAMES = 16

const defaultCreatePeer =(config: RTCConfiguration) => new RTCPeerConnection(config)

function toCandidate(payload: IceCandidatePayload): RTCIceCandidateInit {
  // Audio-only call: one m-line, so a bare candidate string belongs to mid "0" / index 0.
  return typeof payload === 'string' ? { candidate: payload, sdpMid: '0', sdpMLineIndex: 0 } : payload
}

export class CallSession {
  private _state: CallSessionState = { phase: 'idle', callId: null, muted: false, error: null, requestError: null }
  private stream: MediaStream | null = null
  private peer: RTCPeerConnection | null = null
  private pendingIce: RTCIceCandidateInit[] = []
  /** Frames for this alert that arrived while the POST was in flight (the 202 names the call). */
  private early: CallInboundFrame[] = []
  private remoteSet = false
  private connectedSent = false
  private readonly opts: Required<Omit<CallSessionOptions, 'onRemoteStream' | 'onChange'>> &
    Pick<CallSessionOptions, 'onRemoteStream' | 'onChange'>

  constructor(options: CallSessionOptions) {
    this.opts = { getMedia: defaultGetMedia, createPeer: defaultCreatePeer, ...options }
  }

  get state(): CallSessionState {
    return this._state
  }

  get alertId(): string {
    return this.opts.alertId
  }

  get isOver(): boolean {
    return this._state.phase === 'ended'
  }

  /** Runs the whole start sequence. Never throws: failures end up in `state.error`. */
  async start(request: () => Promise<CallAccepted>): Promise<void> {
    if (this._state.phase !== 'idle') return
    this.update({ phase: 'acquiring' })
    try {
      this.stream = await this.opts.getMedia({ audio: true, video: false })
    } catch (error) {
      logger.warn('call: microphone not available', { alert_id: this.alertId, error_name: (error as Error)?.name })
      this.finish('mic_denied')
      return
    }
    if (this.isOver) return this.stopTracks()

    this.update({ phase: 'requesting' })
    let accepted: CallAccepted
    try {
      accepted = await request()
    } catch (error) {
      this.update({ requestError: error })
      this.finish('request_failed')
      return
    }
    this.update({ callId: accepted.call_id })
    // Hang up pressed while the POST was in flight: the server has a call now, end it.
    if (this.isOver) {
      this.sendFrame({ type: 'call.hangup', id: this.alertId, call_id: accepted.call_id })
      return
    }
    // The socket can deliver this call's frames before the 202 (e.g. an instant decline).
    const early = this.early
    this.early = []
    early.forEach((frame) => this.handleFrame(frame))
    if (this.isOver) return // ended by the other side: nothing to offer, nothing to hang up

    this.update({ phase: 'offering' })
    try {
      const peer = this.opts.createPeer({ iceServers: toIceServers(accepted.ice_servers) })
      this.peer = peer
      for (const track of this.stream.getTracks()) peer.addTrack(track, this.stream)
      peer.onicecandidate = (event) => this.onLocalCandidate(event.candidate)
      peer.onconnectionstatechange = () => this.onConnectionState(peer.connectionState)
      peer.ontrack = (event) => this.opts.onRemoteStream?.(event.streams[0] ?? null)
      const offer = await peer.createOffer()
      await peer.setLocalDescription(offer)
      if (this.isOver) return
      const sdp = offer.sdp ?? ''
      if (!this.sendFrame({ type: 'call.offer', id: this.alertId, call_id: accepted.call_id, sdp })) {
        this.hangupBecause('send_failed')
        return
      }
    } catch (error) {
      logger.warn('call: peer setup failed', { alert_id: this.alertId, error_name: (error as Error)?.name })
      this.hangupBecause('setup_failed')
      return
    }
    if (!this.isOver && this.state.phase === 'offering') this.update({ phase: 'waiting' })
  }

  /** Feed every console call frame here; frames for another alert or call are ignored. */
  handleFrame(frame: CallInboundFrame): void {
    if (this.isOver || frame.id !== this.alertId) return
    if (!this._state.callId) {
      if (this._state.phase === 'requesting' && this.early.length < MAX_EARLY_FRAMES) this.early.push(frame)
      return
    }
    if (frame.call_id !== this._state.callId) return
    switch (frame.type) {
      case 'call.answer':
        void this.applyAnswer(frame.sdp)
        return
      case 'call.ice':
        this.addRemoteCandidate(toCandidate(frame.candidate))
        return
      case 'call.reject':
        logger.info('call: declined by the citizen', { alert_id: this.alertId, call_id: frame.call_id })
        this.finish(null)
        return
      case 'call.hangup':
        logger.info('call: ended by the other side', { alert_id: this.alertId, call_id: frame.call_id, reason: frame.reason })
        this.finish(null)
        return
      case 'call.updated':
        if (frame.status && TERMINAL.has(frame.status)) this.finish(null)
        return
    }
  }

  /** Hang up button (and every local failure after the 202). Idempotent. */
  hangup(reason?: 'ICE_FAILED'): void {
    if (this.isOver) return
    const callId = this._state.callId
    if (callId) {
      const frame: ClientCallFrame = { type: 'call.hangup', id: this.alertId, call_id: callId }
      if (reason) frame.reason = reason
      this.sendFrame(frame)
    }
    this.finish(reason === 'ICE_FAILED' ? 'ice_failed' : null)
  }

  setMuted(muted: boolean): void {
    this.stream?.getAudioTracks().forEach((t) => (t.enabled = !muted))
    this.update({ muted })
  }

  /** Page unmount: same as hang up. */
  dispose(): void {
    this.hangup()
  }

  private onLocalCandidate(candidate: RTCIceCandidate | null): void {
    // null = end of candidates: nothing to send (§19.8 has no end-of-candidates frame).
    if (!candidate || this.isOver || !this._state.callId) return
    const frame: ClientCallFrame = {
      type: 'call.ice',
      id: this.alertId,
      call_id: this._state.callId,
      candidate: candidate.toJSON(),
    }
    if (!this.sendFrame(frame)) this.hangupBecause('send_failed')
  }

  private onConnectionState(state: RTCPeerConnectionState): void {
    if (this.isOver || !this._state.callId) return
    if (state === 'connected') {
      if (this._state.phase !== 'connected') this.update({ phase: 'connected' })
      if (!this.connectedSent) {
        this.connectedSent = true
        this.sendFrame({ type: 'call.connected', id: this.alertId, call_id: this._state.callId })
      }
    } else if (state === 'failed') {
      logger.warn('call: ICE failed', { alert_id: this.alertId, call_id: this._state.callId })
      this.hangup('ICE_FAILED')
    }
  }

  private async applyAnswer(sdp: string): Promise<void> {
    const peer = this.peer
    if (!peer || this.remoteSet) return
    try {
      await peer.setRemoteDescription({ type: 'answer', sdp })
      this.remoteSet = true
      const queued = this.pendingIce
      this.pendingIce = []
      for (const c of queued) await peer.addIceCandidate(c)
    } catch (error) {
      logger.warn('call: answer could not be applied', { alert_id: this.alertId, error_name: (error as Error)?.name })
      this.hangupBecause('setup_failed')
    }
  }

  private addRemoteCandidate(candidate: RTCIceCandidateInit): void {
    const peer = this.peer
    if (!peer) return
    if (!this.remoteSet) {
      this.pendingIce.push(candidate)
      return
    }
    peer.addIceCandidate(candidate).catch((error: unknown) => {
      logger.warn('call: remote candidate rejected', { alert_id: this.alertId, error_name: (error as Error)?.name })
    })
  }

  private sendFrame(frame: ClientCallFrame): boolean {
    return this.opts.send(frame)
  }

  private hangupBecause(error: CallError): void {
    if (this.isOver) return
    const callId = this._state.callId
    if (callId) this.sendFrame({ type: 'call.hangup', id: this.alertId, call_id: callId })
    this.finish(error)
  }

  private finish(error: CallError | null): void {
    if (this.isOver) return
    this.peer?.close()
    this.peer = null
    this.pendingIce = []
    this.stopTracks()
    this.opts.onRemoteStream?.(null)
    logger.info('call: ended', { alert_id: this.alertId, call_id: this._state.callId, error })
    this.update({ phase: 'ended', error: error ?? this._state.error })
  }

  private stopTracks(): void {
    this.stream?.getTracks().forEach((t) => t.stop())
    this.stream = null
  }

  private update(patch: Partial<CallSessionState>): void {
    this._state = { ...this._state, ...patch }
    this.opts.onChange?.(this._state)
  }
}
