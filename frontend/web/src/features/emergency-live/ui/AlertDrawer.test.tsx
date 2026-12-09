import { act, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useEmergencyLive } from '../model/useEmergencyLive'
import { A1, active, DINA, detail, json } from '../test/fixtures'
import { FakeSocket, fakeSocketFactory, fakeTone, renderWithProviders, signInDispatcher } from '../test/harness'
import { AlertDrawer } from './AlertDrawer'

const fetchMock = vi.fn<typeof fetch>()
const AUDIO_URL = `http://localhost:9000/media/emergency-media/sos/${A1}/audio.m4a?X-Amz-Signature=stub`
let audioAttached = false

const ws = () => FakeSocket.instances.at(-1)!
const detailCalls = () => fetchMock.mock.calls.filter(([u]) => String(u).endsWith(`/emergency/${A1}`)).length

function OpenDrawer() {
  const live = useEmergencyLive({ createSocket: fakeSocketFactory, createTone: fakeTone })
  return <AlertDrawer alertId={A1} onClose={() => {}} live={live} userId={DINA} />
}

beforeEach(() => {
  FakeSocket.instances = []
  audioAttached = false
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input) => {
    const url = String(input)
    if (url.endsWith('/emergency/active')) return json([active({ id: A1, status: 'ACKNOWLEDGED', seq: 2 })])
    if (url.endsWith(`/emergency/${A1}`)) {
      return json(detail({ id: A1, status: 'ACKNOWLEDGED', seq: audioAttached ? 3 : 2 }, { audio_url: audioAttached ? AUDIO_URL : null }))
    }
    return json({}, 404)
  })
  signInDispatcher()
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('AlertDrawer panic audio (P4-06 R6)', () => {
  it('an open drawer shows the player once the voice note is attached, without reopening', async () => {
    renderWithProviders(<OpenDrawer />)
    act(() => ws().serverOpen())
    // Opened before the citizen attached anything: "Audio not available".
    expect(await screen.findByTestId('audio-unavailable')).toBeInTheDocument()
    const before = detailCalls()

    // The citizen attaches the clip: emergency publishes the usual alert.updated (seq bumped).
    audioAttached = true
    act(() =>
      ws().serverSend({
        type: 'alert.updated',
        id: A1,
        status: 'ACKNOWLEDGED',
        branch: 'AMBULANCE',
        sub_type: 'HEART_BREATHING',
        priority: 'P1',
        handled_by: DINA,
        seq: 3,
      }),
    )

    // Within ~2 s, no close/reopen: one refetch of GET /{id}, the player replaces the notice.
    const player = await screen.findByTestId('audio-player', undefined, { timeout: 2000 })
    expect(player).toHaveAttribute('src', AUDIO_URL)
    expect(screen.queryByTestId('audio-unavailable')).not.toBeInTheDocument()
    await waitFor(() => expect(detailCalls()).toBe(before + 1))
  })
})
