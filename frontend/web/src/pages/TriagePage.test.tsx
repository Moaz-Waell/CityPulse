import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  AttributionControl: () => null,
  NavigationControl: () => null,
  Marker: () => null,
}))

const { TriagePage } = await import('./TriagePage')

const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
const ticket = {
  id: '7c3f4c6c-4432-4cf4-8acc-c1e4173dc9ea',
  category_id: 3,
  status: 'SUBMITTED',
  severity: 'LOW',
  location: { lat: 30.0444, lng: 31.2357 },
  landmark_text: null,
  upvote_count: 0,
  zone_id: null,
  created_at: '2026-12-10T09:00:00Z',
  updated_at: '2026-12-10T09:00:00Z',
}
const fetchMock = vi.fn<typeof fetch>(async (input) => {
  const url = String(input)
  if (url === '/api/civic/categories') {
    return json([{ id: 3, code: 'WATER_SEWAGE', name: 'Water & Sewage', department_id: 3, sla_hours: 24 }])
  }
  if (url === '/api/civic/zones') return json([])
  return json({ items: [ticket], next_cursor: null })
})

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useSession.getState().setSession({
    accessToken: 'a',
    refreshToken: 'r',
    user: { id: 'mona', fullName: 'Mona', role: 'MANAGER', kycStatus: 'VERIFIED' },
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

describe('TriagePage', () => {
  it('renders the title, the four tabs and the New queue from the API', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const router = createMemoryRouter([{ path: '/triage', element: <TriagePage /> }], { initialEntries: ['/triage'] })
    render(
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    )
    expect(screen.getByRole('heading', { level: 1, name: 'Triage' })).toBeInTheDocument()
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['New', 'Triaged', 'Reopened', 'Assigned'])
    expect(await screen.findByText('CP-7C3F4C6C')).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'Water & sewage' })).toBeInTheDocument()
    expect(screen.getByText('Outside all zones')).toBeInTheDocument()
  })
})
