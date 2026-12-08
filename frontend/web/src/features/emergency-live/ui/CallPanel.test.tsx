import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useStore } from 'zustand'
import { useEmergencyLive } from '../model/useEmergencyLive'
import { A1, active, CALL, json, problem } from '../test/fixtures'
import { FakeSocket, fakeSocketFactory, fakeTone, renderWithProviders, signInDispatcher } from '../test/harness'
import { CallPanel } from './CallPanel'

const fetchMock = vi.fn<typeof fetch>()
const track = { enabled: true, stop: vi.fn() }
const getUserMedia = vi.fn(async () => ({ getTracks: () => [track], getAudioTracks: () => [track] }))

class StubPeer {
  connectionState = 'new'
  onicecandidate = null
  onconnectionstatechange = null
  ontrack = null
  addTrack() {}
  async createOffer() {
    return { type: 'offer', sdp: 'v=0 stub' }
  }
  async setLocalDescription() {}
  async setRemoteDescription() {}
  async addIceCandidate() {}
  close() {}
}

function Harness() {
  const live = useEmergencyLive({ createSocket: fakeSocketFactory, createTone: fakeTone })
  const view = useStore(live.store, (s) => s.alerts[A1]?.view)
  return view ? <CallPanel live={live} view={view} /> : null
}

const ws = () => FakeSocket.instances.at(-1)!
const callUpdated = (status: string) =>
  act(() => ws().serverSend({ type: 'call.updated', id: A1, call_id: CALL, status }))

async function mount() {
  fetchMock.mockImplementation(async (input) =>
    String(input).endsWith('/emergency/active') ? json([active()]) : json({ call_id: CALL, status: 'QUEUED', ice_servers: [{ urls: 'stun:x:1' }] }, 202),
  )
  renderWithProviders(<Harness />)
  act(() => ws().serverOpen())
  return screen.findByTestId('call-start')
}

beforeEach(() => {
  FakeSocket.instances = []
  vi.stubGlobal('fetch', fetchMock)
  vi.stubGlobal('RTCPeerConnection', StubPeer)
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
  track.stop.mockClear()
  getUserMedia.mockClear()
  signInDispatcher()
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('CallPanel (R7, FR-13)', () => {
  it('fake provider: Calling… → Ringing → In call mm:ss → Call ended, with no answer ever arriving', async () => {
    await userEvent.click(await mount())
    await waitFor(() => expect(ws().frames().map((f) => f.type)).toContain('call.offer'))
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true, video: false })
    const postCall = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/call'))
    expect(postCall?.[1]?.method).toBe('POST')
    expect(screen.getByTestId('call-status')).toHaveTextContent('Calling…')
    expect(screen.getByTestId('call-hangup')).toBeInTheDocument()

    await callUpdated('QUEUED')
    await callUpdated('RINGING')
    expect(screen.getByTestId('call-status')).toHaveTextContent('Ringing')
    await callUpdated('IN_PROGRESS')
    expect(screen.getByTestId('call-status')).toHaveTextContent(/In call 00:0\d/)
    await callUpdated('COMPLETED')
    expect(screen.getByTestId('call-status')).toHaveTextContent('Call ended')
    expect(track.stop).toHaveBeenCalled()
    expect(screen.getByTestId('call-start')).toBeEnabled()
  })

  it('a new call shows "Calling…" at once, not the previous call\'s "No answer"', async () => {
    // Found in the live check: the old status stayed for ~100 ms until the new call's QUEUED frame.
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith('/emergency/active')
        ? json([active({}, { call: { call_id: 'older-call', status: 'NO_ANSWER' } })])
        : new Promise<Response>(() => {}), // POST /call still in flight
    )
    renderWithProviders(<Harness />)
    act(() => ws().serverOpen())
    expect(await screen.findByTestId('call-status')).toHaveAttribute('data-call-status', 'NO_ANSWER')
    await userEvent.click(screen.getByTestId('call-start'))
    await waitFor(() => expect(screen.getByTestId('call-status')).toHaveAttribute('data-call-status', 'QUEUED'))
    expect(screen.getByTestId('call-status')).toHaveTextContent('Calling…')
  })

  it('Hang up sends call.hangup with the alert and call ids', async () => {
    await userEvent.click(await mount())
    await waitFor(() => expect(screen.getByTestId('call-hangup')).toBeInTheDocument())
    await waitFor(() => expect(ws().frames().map((f) => f.type)).toContain('call.offer'))
    await userEvent.click(screen.getByTestId('call-hangup'))
    expect(ws().frames().at(-1)).toEqual({ type: 'call.hangup', id: A1, call_id: CALL })
    expect(track.stop).toHaveBeenCalled()
  })

  it('mic denied: one-line help and no POST', async () => {
    getUserMedia.mockRejectedValueOnce(new DOMException('denied', 'NotAllowedError'))
    await userEvent.click(await mount())
    expect(await screen.findByTestId('call-error')).toHaveTextContent('Microphone blocked.')
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith('/call'))).toBe(false)
  })

  it('409 CALL_IN_PROGRESS: shows its meaning and releases the mic', async () => {
    await mount()
    fetchMock.mockImplementation(async () => problem(409, 'CALL_IN_PROGRESS'))
    await userEvent.click(screen.getByTestId('call-start'))
    expect(await screen.findByTestId('call-error')).toHaveTextContent('A call to this citizen is already in progress.')
    expect(track.stop).toHaveBeenCalled()
  })

  it('503 from POST /call: Call stays disabled while "wait N s" counts down (§18)', async () => {
    await mount()
    fetchMock.mockImplementation(async () => problem(503, 'SERVICE_UNAVAILABLE', {}, { 'Retry-After': '2' }))
    await userEvent.click(screen.getByTestId('call-start'))
    await waitFor(() => expect(screen.getByTestId('call-start')).toHaveTextContent('Wait 2 s'))
    expect(screen.getByTestId('call-start')).toBeDisabled()
    expect(screen.getByTestId('call-error')).toHaveTextContent('The emergency service is busy.')
    expect(track.stop).toHaveBeenCalled()
    await waitFor(() => expect(screen.getByTestId('call-start')).toBeEnabled(), { timeout: 3500 })
  }, 10_000)

  it("another dispatcher's active call disables Call with the reason", async () => {
    await mount()
    await callUpdated('RINGING')
    expect(screen.getByTestId('call-start')).toBeDisabled()
    expect(screen.getByText('A call is already active for this alert.')).toBeInTheDocument()
    expect(screen.getByTestId('call-status')).toHaveTextContent('Ringing')
  })
})
