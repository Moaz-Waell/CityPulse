import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type ReactNode, type Ref, useEffect } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type Role, useSession } from '@/shared/auth/session'
import { setLanguage } from '@/shared/i18n'
// Test-only fixtures (shaped like the P3-01 report §10); production code reaches the feature via index.ts.
/* eslint-disable boundaries/dependencies */
import {
  categories,
  detailA,
  json,
  page,
  ticketA,
  ticketB,
  ticketC,
  zones,
} from '@/features/civic-map/test/fixtures'
/* eslint-enable boundaries/dependencies */

// jsdom has no WebGL: the map is a stub that hands out a fake MapRef and records layer props.
const fakeMap = {
  getBounds: () => ({ getWest: () => 31.2, getSouth: () => 30.03, getEast: () => 31.26, getNorth: () => 30.07 }),
  getCenter: () => ({ lat: 30.05, lng: 31.23 }),
  getZoom: () => 13,
  flyTo: vi.fn(),
  easeTo: vi.fn(),
  getSource: vi.fn(),
}
const sources: Record<string, unknown> = {}
const layerFilters: Record<string, unknown> = {}

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => ({
  default: function MapStub({
    children,
    ref,
    onLoad,
  }: {
    children: ReactNode
    ref?: Ref<unknown>
    onLoad?: () => void
  }) {
    useEffect(() => {
      if (typeof ref === 'function') ref(fakeMap)
      else if (ref) (ref as { current: unknown }).current = fakeMap
      onLoad?.()
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])
    return <div data-testid="maplibre">{children}</div>
  },
  AttributionControl: () => null,
  NavigationControl: () => null,
  Popup: () => null,
  Source: ({ id, data, children }: { id: string; data: unknown; children: ReactNode }) => {
    sources[id] = data
    return <>{children}</>
  },
  Layer: ({ id, filter }: { id: string; filter?: unknown }) => {
    layerFilters[id] = filter
    return null
  },
}))

const { CivicMapPage } = await import('./CivicMapPage')

const fetchMock = vi.fn<typeof fetch>()
const calls = () => fetchMock.mock.calls.map(([url]) => String(url))
const ticketCalls = () => calls().filter((u) => u.startsWith('/api/civic/tickets?'))

/** Routes by path: categories, zones, ticket list (one page unless overridden), ticket detail. */
function routeFetch(over: { list?: () => Response; detail?: () => Response } = {}) {
  fetchMock.mockImplementation(async (input) => {
    const url = String(input)
    if (url === '/api/civic/categories') return json(categories)
    if (url === '/api/civic/zones') return json(zones)
    if (url.startsWith('/api/civic/tickets?')) return over.list?.() ?? json(page([ticketA, ticketB, ticketC]))
    if (url.startsWith('/api/civic/tickets/')) return over.detail?.() ?? json(detailA())
    return json({ type: 'about:blank', title: 'Not found', status: 404 }, 404)
  })
}

function signIn(role: Role) {
  useSession.getState().setSession({
    accessToken: 'access',
    refreshToken: 'refresh',
    user: { id: `id-${role}`, fullName: role, role, kycStatus: 'VERIFIED' },
  })
}

function renderPage(path = '/civic') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } })
  const router = createMemoryRouter([{ path: '/civic', element: <CivicMapPage /> }], { initialEntries: [path] })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { router, client }
}

const search = (router: ReturnType<typeof renderPage>['router']) => new URLSearchParams(router.state.location.search)

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  fakeMap.flyTo.mockReset()
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

describe('CivicMapPage as DISPATCHER', () => {
  it('loads pins and table with the viewport bbox and never calls /zones', async () => {
    signIn('DISPATCHER')
    routeFetch()
    renderPage()
    expect(await screen.findByRole('button', { name: 'Open ticket CP-7B1CDEAF' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Zone')).not.toBeInTheDocument()
    expect(calls()).not.toContain('/api/civic/zones')
    const q = new URL(ticketCalls()[0]!, 'http://x').searchParams
    expect(q.getAll('status')).toEqual([
      'SUBMITTED',
      'TRIAGED',
      'ASSIGNED',
      'EN_ROUTE',
      'IN_PROGRESS',
      'RESOLVED',
      'DISPUTED_ESCALATED',
      'REOPENED',
    ])
    expect(q.get('bbox')).toBe('31.20000,30.03000,31.26000,30.07000')
    expect(q.get('limit')).toBe('100')
    // Zone column shows the id for a dispatcher.
    const row = screen.getByRole('button', { name: 'Open ticket CP-7B1CDEAF' }).closest('tr')!
    expect(within(row).getByText('1')).toBeInTheDocument()
    // The i18n label of the triage page, not the API name 'Roads & Pavement' (P7-04 R10).
    expect(within(row).getByText('Roads & pavement')).toBeInTheDocument()
    expect(within(row).getByText('Submitted')).toBeInTheDocument()
    // One clustered source with all three tickets.
    expect((sources['civic-tickets'] as { features: unknown[] }).features).toHaveLength(3)
  })

  it('status chips and the category filter change the URL and the request', async () => {
    signIn('DISPATCHER')
    routeFetch()
    const { router } = renderPage()
    await screen.findByRole('button', { name: 'Open ticket CP-7B1CDEAF' })
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Fixed' }))
    await user.click(screen.getByRole('button', { name: 'Closed' }))
    await user.selectOptions(screen.getByLabelText('Category'), '2')
    expect(search(router).get('groups')).toBe('open,inWork,disputed,closed')
    expect(search(router).get('category')).toBe('2')
    await waitFor(() => {
      const q = new URL(ticketCalls().at(-1)!, 'http://x').searchParams
      expect(q.get('category_id')).toBe('2')
      expect(q.getAll('status')).toContain('REJECTED')
      expect(q.getAll('status')).not.toContain('RESOLVED')
    })
  })

  it('"only in view" off sends no bbox; clear all resets the URL', async () => {
    signIn('DISPATCHER')
    routeFetch()
    const { router } = renderPage('/civic?groups=closed&category=1')
    await waitFor(() => expect(ticketCalls().length).toBeGreaterThan(0))
    const user = userEvent.setup()
    await user.click(screen.getByRole('checkbox', { name: 'Only tickets in the map view' }))
    expect(search(router).get('inView')).toBe('0')
    await waitFor(() => expect(new URL(ticketCalls().at(-1)!, 'http://x').searchParams.has('bbox')).toBe(false))
    await user.click(screen.getByRole('button', { name: 'Clear all' }))
    expect(search(router).has('groups')).toBe(false)
    expect(search(router).has('category')).toBe(false)
    expect(search(router).has('inView')).toBe(false)
  })

  it('stops after 5 pages and says so', async () => {
    signIn('DISPATCHER')
    let n = 0
    routeFetch({ list: () => json(page([{ ...ticketA, id: `7b1cdeaf-0000-4000-8000-00000000000${n++}` }], `c${n}`)) })
    renderPage()
    expect(await screen.findByText('Showing the newest 500 — zoom in')).toBeInTheDocument()
    expect(ticketCalls()).toHaveLength(5)
    expect(new URL(ticketCalls()[1]!, 'http://x').searchParams.get('cursor')).toBe('c1')
  })

  it('shows the problem title and offers retry only when retryable', async () => {
    signIn('DISPATCHER')
    routeFetch({
      list: () => json({ type: 'x', title: 'Civic service unavailable', status: 503, retryable: true }, 503),
    })
    renderPage()
    expect(await screen.findByText('Civic service unavailable')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('shows the empty state when nothing matches', async () => {
    signIn('DISPATCHER')
    routeFetch({ list: () => json(page([])) })
    renderPage()
    expect(await screen.findByText('No tickets match these filters')).toBeInTheDocument()
  })
})

describe('category labels and map size (P7-04 R10)', () => {
  afterEach(() => act(() => setLanguage('en')))

  it('uses the category label in the table, the pins and the drawer; an unknown code keeps the API name', async () => {
    signIn('MANAGER')
    const added = { ...categories[0]!, id: 9, code: 'PLAYGROUND_DAMAGE', name: 'Damaged playground equipment' }
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/api/civic/categories') return json([...categories, added])
      if (url === '/api/civic/zones') return json(zones)
      if (url.startsWith('/api/civic/tickets?')) return json(page([ticketA, { ...ticketB, category_id: 9 }]))
      return json(detailA())
    })
    renderPage(`/civic?ticket=${ticketA.id}`)
    const row = (await screen.findByRole('button', { name: 'Open ticket CP-7B1CDEAF', hidden: true })).closest('tr')!
    await waitFor(() => expect(within(row).getByText('Roads & pavement')).toBeInTheDocument())
    expect(screen.getByText('Damaged playground equipment', { selector: 'td *' })).toBeInTheDocument()
    const drawer = await screen.findByRole('dialog', { name: 'CP-7B1CDEAF' })
    expect(await within(drawer).findByText('Roads & pavement')).toBeInTheDocument()
    const pins = (sources['civic-tickets'] as { features: { properties: { category: string } }[] }).features
    expect(pins.map((f) => f.properties.category)).toEqual(['Roads & pavement', 'Damaged playground equipment'])

    act(() => setLanguage('ar'))
    await waitFor(() => expect(within(row).getByText('الطرق والأرصفة')).toBeInTheDocument())
  })

  it('gives the map a share of the height when stacked (no size outside the token scale)', async () => {
    signIn('DISPATCHER')
    routeFetch()
    renderPage()
    const map = (await screen.findByTestId('cp-map')).closest('section')!
    // jsdom has no layout; e2e/civic.spec.ts measures the real height at 1024, 1280 and 1600 px.
    expect(map).toHaveClass('flex-3', 'min-h-0', 'xl:w-3/5')
    expect(map.className).not.toMatch(/(^|\s)h-\d/)
  })
})

describe('CivicMapPage as MANAGER', () => {
  it('offers the zone filter, names zones and draws the selected zone outline', async () => {
    signIn('MANAGER')
    routeFetch()
    const { router } = renderPage()
    const zone = await screen.findByLabelText('Zone')
    await screen.findByRole('option', { name: 'Downtown' })
    expect(calls()).toContain('/api/civic/zones')
    await userEvent.setup().selectOptions(zone, '1')
    expect(search(router).get('zone')).toBe('1')
    await waitFor(() => expect(new URL(ticketCalls().at(-1)!, 'http://x').searchParams.get('zone_id')).toBe('1'))
    await waitFor(() => expect((sources['civic-zone'] as { features: unknown[] }).features).toHaveLength(1))
    expect(screen.getAllByText('Downtown').length).toBeGreaterThan(1) // option + table cells
  })
})

describe('selection and drawer', () => {
  it('row click selects, flies past the cluster zoom and opens the drawer with photos and history', async () => {
    signIn('DISPATCHER')
    routeFetch()
    const { router } = renderPage()
    const refBtn = await screen.findByRole('button', { name: 'Open ticket CP-7B1CDEAF' })
    await userEvent.setup().click(refBtn.closest('tr')!)
    expect(search(router).get('ticket')).toBe(ticketA.id)
    expect(fakeMap.flyTo).toHaveBeenCalledWith({ center: [31.2357, 30.0444], zoom: 16 })
    expect(refBtn.closest('tr')).toHaveAttribute('aria-selected', 'true')
    expect(layerFilters['civic-tickets-selected']).toEqual([
      'all',
      ['!', ['has', 'point_count']],
      ['==', ['get', 'id'], ticketA.id],
    ])

    const drawer = await screen.findByRole('dialog', { name: 'CP-7B1CDEAF' })
    const photos = await within(drawer).findAllByRole('img')
    expect(photos).toHaveLength(2)
    expect(photos[0]).toHaveAttribute('alt', 'Report photo 1 of ticket CP-7B1CDEAF')
    expect(photos[0]).toHaveAttribute('loading', 'lazy')
    expect(within(drawer).getByText('Confirmed on site photo')).toBeInTheDocument()
    expect(within(drawer).getByText(/by Manager/)).toBeInTheDocument()
    expect(within(drawer).getByText('30.04440, 31.23570')).toBeInTheDocument()
    // No PII: the detail fixture has none, and the drawer asks for nothing else.
    expect(drawer.textContent).not.toMatch(/\+20|reporter/i)
  })

  it('refetches the detail once on an image error and retries with the new URLs', async () => {
    signIn('DISPATCHER')
    let version = 0
    routeFetch({ detail: () => json(detailA(`v${++version}`)) })
    renderPage(`/civic?ticket=${ticketA.id}`)
    const drawer = await screen.findByRole('dialog', { name: 'CP-7B1CDEAF' })
    const first = await within(drawer).findAllByRole('img')
    expect(first[0]!.getAttribute('src')).toContain('Signature=v1')
    const detailCalls = () => calls().filter((u) => u === `/api/civic/tickets/${ticketA.id}`).length
    expect(detailCalls()).toBe(1)

    act(() => {
      fireEvent.error(first[0]!)
      fireEvent.error(first[1]!) // same expiry: the second error must not refetch again
    })
    await waitFor(() => expect(within(drawer).getAllByRole('img')[0]!.getAttribute('src')).toContain('Signature=v2'))
    expect(detailCalls()).toBe(2)

    // The fresh URLs fail too: no third request, the photo shows the "could not load" tile.
    act(() => fireEvent.error(within(drawer).getAllByRole('img')[0]!))
    expect(detailCalls()).toBe(2)
    expect(within(drawer).getAllByTitle('This photo could not be loaded.')).toHaveLength(1)
  })

  it('a different ticket gets its own retry', async () => {
    signIn('DISPATCHER')
    let version = 0
    routeFetch({
      detail: () => {
        version++
        return json(version <= 2 ? detailA(`a${version}`) : { ...detailA(`b${version}`), id: ticketC.id })
      },
    })
    const { router } = renderPage(`/civic?ticket=${ticketA.id}`)
    let drawer = await screen.findByRole('dialog', { name: 'CP-7B1CDEAF' })
    const imgs = await within(drawer).findAllByRole('img')
    act(() => fireEvent.error(imgs[0]!))
    await waitFor(() => expect(within(drawer).getAllByRole('img')[0]!.getAttribute('src')).toContain('a2'))

    await act(() => router.navigate(`/civic?ticket=${ticketC.id}`))
    drawer = await screen.findByRole('dialog', { name: 'CP-FF00AA11' })
    await within(drawer).findAllByRole('img')
    await waitFor(() => expect(within(drawer).getAllByRole('img')[0]!.getAttribute('src')).toContain('b3'))
    act(() => fireEvent.error(within(drawer).getAllByRole('img')[0]!))
    await waitFor(() => expect(within(drawer).getAllByRole('img')[0]!.getAttribute('src')).toContain('b4'))
  })

  it('Esc closes the drawer and removes ticket= from the URL', async () => {
    signIn('DISPATCHER')
    routeFetch()
    const { router } = renderPage(`/civic?ticket=${ticketA.id}&groups=open`)
    await screen.findByRole('dialog', { name: 'CP-7B1CDEAF' })
    await userEvent.setup().keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(search(router).has('ticket')).toBe(false)
    expect(search(router).get('groups')).toBe('open')
  })

  it('the close button also clears ticket=', async () => {
    signIn('DISPATCHER')
    routeFetch()
    const { router } = renderPage(`/civic?ticket=${ticketA.id}`)
    const drawer = await screen.findByRole('dialog', { name: 'CP-7B1CDEAF' })
    await userEvent.setup().click(within(drawer).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(search(router).has('ticket')).toBe(false))
  })
})

describe('table sorting', () => {
  it('sorts by upvotes when the header is clicked, then reverses', async () => {
    signIn('DISPATCHER')
    routeFetch()
    renderPage()
    await screen.findByRole('button', { name: 'Open ticket CP-7B1CDEAF' })
    const refs = () =>
      screen
        .getAllByRole('button', { name: /^Open ticket / })
        .map((b) => b.textContent)
    expect(refs()).toEqual(['CP-0A2B3C4D', 'CP-7B1CDEAF', 'CP-FF00AA11']) // newest first
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: /^Upvotes/ }))
    expect(refs()).toEqual(['CP-FF00AA11', 'CP-7B1CDEAF', 'CP-0A2B3C4D'])
    await user.click(screen.getByRole('button', { name: /^Upvotes/ }))
    expect(refs()).toEqual(['CP-0A2B3C4D', 'CP-7B1CDEAF', 'CP-FF00AA11'])
  })

  it('selects a row from the keyboard', async () => {
    signIn('DISPATCHER')
    routeFetch()
    const { router } = renderPage()
    const btn = await screen.findByRole('button', { name: 'Open ticket CP-0A2B3C4D' })
    btn.focus()
    await userEvent.setup().keyboard('{Enter}')
    expect(search(router).get('ticket')).toBe(ticketB.id)
  })
})
