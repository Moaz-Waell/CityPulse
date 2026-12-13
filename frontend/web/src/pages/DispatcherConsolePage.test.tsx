import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useToastStore } from '@/shared/design-system'
// Test-only harness and fixtures; production code reaches the feature via index.ts.
/* eslint-disable boundaries/dependencies */
import { A1, A2, A3, active, alertNewFrame, detail, json } from '@/features/emergency-live/test/fixtures'
import {
  FakeSocket,
  fakeSocketFactory,
  fakeTone,
  renderWithProviders,
  signInDispatcher,
} from '@/features/emergency-live/test/harness'
/* eslint-enable boundaries/dependencies */
import { DispatcherConsolePage } from './DispatcherConsolePage'

vi.mock('@/shared/map/worker', () => ({}))
// jsdom has no WebGL: the map is a stub; markers render their DOM children.
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children: ReactNode }) => <div data-testid="maplibre">{children}</div>,
  AttributionControl: () => <span>© OpenStreetMap contributors</span>,
  NavigationControl: () => null,
  Source: ({ children }: { children: ReactNode }) => <>{children}</>,
  Layer: () => null,
  Marker: ({ children, longitude, latitude }: { children: ReactNode; longitude: number; latitude: number }) => (
    <div data-testid="marker" data-lng={longitude} data-lat={latitude}>
      {children}
    </div>
  ),
}))

const fetchMock = vi.fn<typeof fetch>()
let activeItems = [active({ id: A1, created_at: '2026-12-08T09:59:00Z' })]
let tone: ReturnType<typeof fakeTone>

const ws = () => FakeSocket.instances.at(-1)!
const send = (frame: unknown) => act(() => ws().serverSend(frame))
const activeCalls = () => fetchMock.mock.calls.filter(([u]) => String(u).endsWith('/emergency/active')).length
const rows = () => screen.queryAllByTestId('alert-row').map((r) => r.getAttribute('data-alert-id'))

async function mount() {
  renderWithProviders(<DispatcherConsolePage liveOptions={{ createSocket: fakeSocketFactory, createTone: () => tone }} />)
  act(() => ws().serverOpen())
  await waitFor(() => expect(rows()).toEqual(activeItems.map((i) => i.alert.id)))
}

beforeEach(() => {
  FakeSocket.instances = []
  activeItems = [active({ id: A1, created_at: '2026-12-08T09:59:00Z' })]
  tone = fakeTone()
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input) => {
    const url = String(input)
    if (url.endsWith('/emergency/active')) return json(activeItems)
    if (url.includes('/emergency/history')) {
      return json({ items: [detail({ id: A3, status: 'CLOSED' }).alert], next_cursor: null })
    }
    const id = url.match(/\/emergency\/([0-9a-f-]{36})$/)?.[1]
    if (id) return json(detail({ id, status: 'CLOSED', seq: 9 }))
    return json({}, 404)
  })
  signInDispatcher()
  useToastStore.getState().dismiss()
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

describe('DispatcherConsolePage (P4-04)', () => {
  it('loads GET /active after the socket opens and shows the rail, the map and the OSM attribution', async () => {
    await mount()
    expect(screen.getByTestId('dispatcher-rail')).toBeInTheDocument()
    expect(screen.getAllByTestId('sos-marker')).toHaveLength(1)
    expect(screen.getByText('© OpenStreetMap contributors')).toBeInTheDocument()
    expect(JSON.parse(ws().sent[0]!)).toEqual({ type: 'auth', token: 'jwt-test' })
    // Alerts already waiting when the console opened pulse, but do not ring.
    expect(tone.plays).toBe(0)
    expect(screen.getAllByTestId('alert-row')[0]).toHaveClass('cp-row-pulse')
  })

  it('alert.new: row + marker + emergency toast; sound once per alert, not per frame; mute stops it', async () => {
    await mount()
    await userEvent.click(screen.getByTestId('dispatcher-rail')) // user gesture → audio unlocked
    await waitFor(() => expect(tone.unlocked).toBe(true))
    await send(alertNewFrame({ id: A2, priority: 'P2', created_at: '2026-12-08T10:00:10Z' }))
    expect(rows()).toEqual([A1, A2])
    expect(tone.plays).toBe(1)
    expect(useToastStore.getState().current).toMatchObject({ tone: 'emergency', title: 'New SOS alert' })
    await send(alertNewFrame({ id: A2, priority: 'P2', created_at: '2026-12-08T10:00:10Z' }))
    expect(tone.plays).toBe(1)
    await userEvent.click(screen.getByTestId('sound-toggle'))
    await send(alertNewFrame({ id: A3, created_at: '2026-12-08T10:00:20Z' }))
    expect(tone.plays).toBe(1)
    expect(window.localStorage.getItem('citypulse.dispatcher.soundMuted')).toBe('1')
  })

  it('shows "Click to enable sound" until the browser allows audio', async () => {
    await mount()
    const enable = screen.getByTestId('sound-enable')
    await userEvent.click(enable)
    await waitFor(() => expect(screen.queryByTestId('sound-enable')).not.toBeInTheDocument())
  })

  it('alert.updated applies only newer seq; RECEIVED stops pulsing once acknowledged', async () => {
    await mount()
    const update = (status: string, seq: number) =>
      send({ type: 'alert.updated', id: A1, status, branch: 'AMBULANCE', sub_type: 'HEART_BREATHING', priority: 'P1', handled_by: 'x', seq })
    await update('DISPATCHED', 3)
    await update('ACKNOWLEDGED', 2)
    const row = screen.getAllByTestId('alert-row')[0]!
    expect(row).toHaveAttribute('data-status', 'DISPATCHED')
    expect(row).not.toHaveClass('cp-row-pulse')
  })

  it('queue row: two 48 px lines — chip, tag, elapsed, status on line 1; sub-type, KYC hint, icons on line 2', async () => {
    // Found in the live check: in one 32 px line the sub-type was 0 px wide and the status badge was clipped.
    activeItems = [active({ id: A1, reporter_kyc_status: 'UNVERIFIED' })]
    await mount()
    await send({ type: 'signal.lost', id: A1, last_ts: '2026-12-08T10:00:03Z' })
    const row = screen.getAllByTestId('alert-row')[0]!
    expect(row).toHaveClass('h-12')
    const line1 = within(row).getByTestId('row-line-1')
    const line2 = within(row).getByTestId('row-line-2')
    expect(line1).toHaveTextContent('P1')
    expect(line1).toHaveTextContent('Ambulance')
    expect(within(line1).getByTestId('elapsed')).toBeInTheDocument()
    expect(line1).toHaveTextContent('New alert')
    expect(within(line2).getByText('Heart or breathing problem')).toBeInTheDocument()
    expect(within(line2).getByTestId('kyc-hint')).toHaveTextContent('ID not verified')
    expect(within(line2).getByTestId('row-signal-lost')).toBeInTheDocument()
  })

  it('position moves the marker; signal.lost shows the overlay; signal.back clears it', async () => {
    await mount()
    await send({ type: 'position', id: A1, lat: 30.05, lng: 31.24, acc: 6, ts: '2026-12-08T10:00:03Z' })
    expect(screen.getByTestId('marker')).toHaveAttribute('data-lat', '30.05')
    await send({ type: 'signal.lost', id: A1, last_ts: '2026-12-08T10:00:03Z' })
    expect(screen.getByTestId('sos-marker')).toHaveAttribute('data-signal-lost', 'true')
    expect(screen.getByTestId('signal-lost-label')).toHaveTextContent(/Signal lost · \d+ s/)
    expect(screen.getByTestId('row-signal-lost')).toBeInTheDocument()
    await send({ type: 'signal.back', id: A1 })
    expect(screen.queryByTestId('signal-lost-label')).not.toBeInTheDocument()
  })

  it('after a reconnect (1013) it reloads GET /active; an alert that went final offline moves to Recent', async () => {
    activeItems = [active({ id: A1 }), active({ id: A2 })]
    await mount()
    activeItems = [active({ id: A2 })]
    act(() => ws().close(1013))
    expect(await screen.findByTestId('connection-banner')).toHaveAttribute('data-state', 'reconnecting')
    await waitFor(() => expect(FakeSocket.instances).toHaveLength(2), { timeout: 2000 })
    act(() => ws().serverOpen())
    await waitFor(() => expect(activeCalls()).toBe(2))
    await waitFor(() => expect(rows()).toEqual([A2]))
    await userEvent.click(screen.getByTestId('recent-toggle'))
    expect(screen.getAllByTestId('recent-row').map((r) => r.getAttribute('data-alert-id'))).toEqual([A1])
  })

  it('refused with 1013 during the outage: keeps retrying and shows an SOS stored meanwhile once, without a reload', async () => {
    await mount()
    act(() => ws().close(1013))
    for (const n of [2, 3]) {
      await waitFor(() => expect(FakeSocket.instances).toHaveLength(n), { timeout: 3000 })
      act(() => ws().serverOpen())
      act(() => ws().close(1013)) // the feed is still down
    }
    activeItems = [active({ id: A2 }), active({ id: A1 })]
    await waitFor(() => expect(FakeSocket.instances).toHaveLength(4), { timeout: 4000 })
    act(() => ws().serverOpen())
    await waitFor(() => expect(rows()).toContain(A2))
    await send(alertNewFrame({ id: A2 })) // also delivered live: still one row
    expect([...rows()].sort()).toEqual([A1, A2].sort())
  }, 15_000)

  it('click a row → drawer with GET /{id} detail and never a phone number', async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/emergency/active')) return json(activeItems)
      return json(detail({ id: A1 }))
    })
    await mount()
    await userEvent.click(screen.getAllByTestId('alert-row')[0]!)
    const drawer = await screen.findByRole('dialog')
    expect(await within(drawer).findByTestId('timeline')).toBeInTheDocument()
    expect(within(drawer).getByTestId('audio-unavailable')).toHaveTextContent('Audio not available')
    expect(within(drawer).getByTestId('action-acknowledge')).toBeEnabled()
    expect(within(drawer).getByTestId('call-panel')).toBeInTheDocument()
    expect(drawer.textContent).not.toMatch(/\+20\d{9,10}|\b01[0125]\d{8}\b/)
  })

  it('panic audio: one refetch for a fresh URL after a player error, then "Audio not available" for good', async () => {
    let signed = 0
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/emergency/active')) return json(activeItems)
      signed += 1
      return json(detail({ id: A1, audio_available: true }, { audio_url: `http://localhost:9000/media/a.m4a?v=${signed}` }))
    })
    await mount()
    await userEvent.click(screen.getAllByTestId('alert-row')[0]!)
    const player = await screen.findByTestId('audio-player')
    expect(player).toHaveAttribute('src', 'http://localhost:9000/media/a.m4a?v=1')
    fireEvent.error(player)
    await waitFor(() => expect(screen.getByTestId('audio-player')).toHaveAttribute('src', 'http://localhost:9000/media/a.m4a?v=2'))
    fireEvent.error(screen.getByTestId('audio-player'))
    expect(await screen.findByTestId('audio-unavailable')).toHaveTextContent('Audio not available')
    await new Promise((r) => setTimeout(r, 50))
    expect(signed).toBe(2)
    expect(screen.queryByTestId('audio-player')).not.toBeInTheDocument()
  })

  it('a terminal call.updated re-reads the open alert once the archive has the call (Calls list not stale)', async () => {
    // Found in the live check: the drawer kept "No calls yet." after a call ended,
    // until some later alert.updated happened to refetch GET /{id}.
    let archived = false
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/emergency/active')) return json(activeItems)
      const calls = archived
        ? [{ id: 'c-1', status: 'COMPLETED', requested_at: '2026-12-08T10:00:05Z', answered_at: '2026-12-08T10:00:08Z', ended_at: '2026-12-08T10:00:13Z', duration_sec: 5 }]
        : []
      return json(detail({ id: A1 }, { calls }))
    })
    await mount()
    await userEvent.click(screen.getAllByTestId('alert-row')[0]!)
    const drawer = await screen.findByRole('dialog')
    expect(await within(drawer).findByTestId('timeline')).toBeInTheDocument()
    expect(within(drawer).queryByTestId('calls')).not.toBeInTheDocument()
    expect(within(drawer).getByTestId('calls-empty')).toHaveTextContent('No calls yet.')
    await send({ type: 'call.updated', id: A1, call_id: 'c-1', status: 'IN_PROGRESS' })
    archived = true
    await send({ type: 'call.updated', id: A1, call_id: 'c-1', status: 'COMPLETED' })
    expect(await within(drawer).findByTestId('calls', {}, { timeout: 4000 })).toHaveTextContent('5 s')
    expect(within(drawer).queryByTestId('calls-empty')).not.toBeInTheDocument()
  })

  it('keyboard: ↓ selects the next row, Enter opens it', async () => {
    activeItems = [active({ id: A1, created_at: '2026-12-08T09:00:00Z' }), active({ id: A2, created_at: '2026-12-08T09:10:00Z' })]
    await mount()
    const list = screen.getByTestId('alert-queue')
    list.focus()
    await userEvent.keyboard('{ArrowDown}{ArrowDown}')
    expect(screen.getAllByTestId('alert-row')[1]).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{Enter}')
    expect(await screen.findByRole('dialog')).toBeInTheDocument()
  })

  it('History drawer lists GET /history; a row opens the read-only detail', async () => {
    await mount()
    await userEvent.click(screen.getByTestId('history-open'))
    const row = await screen.findByTestId('history-row')
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes('/emergency/history?from='))).toBe(true)
    await userEvent.click(row)
    // The detail drawer stacks on the history drawer (Radix hides the one below from assistive tech).
    const detailDrawer = (await screen.findByText('Read only')).closest('[role="dialog"]') as HTMLElement
    expect(detailDrawer).not.toHaveAttribute('aria-hidden')
    expect(within(detailDrawer).getByTestId('alert-drawer-body')).toHaveAttribute('data-alert-id', A3)
    expect(within(detailDrawer).queryByTestId('action-bar')).not.toBeInTheDocument()
    expect(within(detailDrawer).queryByTestId('call-panel')).not.toBeInTheDocument()
  })
})
