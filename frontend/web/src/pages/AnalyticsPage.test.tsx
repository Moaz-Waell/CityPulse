import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type ReactNode, type Ref, useEffect } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setLanguage } from '@/shared/i18n'
// Test-only fixtures (P6-01 report §10 bodies); production code reaches the feature via index.ts.
/* eslint-disable boundaries/dependencies */
import {
  categories,
  crewRatings,
  crews,
  heatmapLive,
  heatmapView,
  json,
  responseTimesCategory,
  responseTimesCrew,
} from '@/features/analytics/test/fixtures'
/* eslint-enable boundaries/dependencies */

// jsdom has no WebGL: the map is a stub that hands out a fake MapRef and records layer props.
const fakeMap = {
  getBounds: () => ({ getWest: () => 31.2, getSouth: () => 30.03, getEast: () => 31.26, getNorth: () => 30.07 }),
  getCenter: () => ({ lat: 30.05, lng: 31.23 }),
  getZoom: () => 12,
}
const sources: Record<string, unknown> = {}
/** false → the stub never fires onLoad (tiles server down or slow). */
let mapLoads = true
const layers: Record<string, { type: string; paint: Record<string, unknown> }> = {}

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => ({
  default: function MapStub({ children, ref, onLoad }: { children: ReactNode; ref?: Ref<unknown>; onLoad?: () => void }) {
    useEffect(() => {
      if (typeof ref === 'function') ref(fakeMap)
      else if (ref) (ref as { current: unknown }).current = fakeMap
      if (mapLoads) onLoad?.()
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])
    return <div data-testid="maplibre">{children}</div>
  },
  AttributionControl: ({ customAttribution }: { customAttribution?: string }) => <span>{customAttribution}</span>,
  NavigationControl: () => null,
  Popup: () => null,
  Source: ({ id, data, children }: { id: string; data: unknown; children: ReactNode }) => {
    sources[id] = data
    return <>{children}</>
  },
  Layer: (props: { id: string; type: string; paint: Record<string, unknown> }) => {
    layers[props.id] = props
    return null
  },
}))

const { AnalyticsPage } = await import('./AnalyticsPage')

const NOW = Date.parse('2026-12-12T14:37:42Z')
const TO = '2026-12-12T14%3A37%3A00Z'
const FROM_30 = '2026-11-12T14%3A37%3A00Z'
const FROM_7 = '2026-12-05T14%3A37%3A00Z'
const BBOX = 'bbox=31.2%2C30.03%2C31.26%2C30.07'

const fetchMock = vi.fn<typeof fetch>()
const calls = () => fetchMock.mock.calls.map(([u]) => String(u))
const heatCalls = () => calls().filter((u) => u.startsWith('/api/civic/analytics/heatmap'))

function routeFetch() {
  fetchMock.mockImplementation(async (input) => {
    const url = String(input)
    if (url === '/api/civic/categories?include_inactive=true') return json(categories)
    if (url === '/api/civic/crews') return json(crews)
    if (url.startsWith('/api/civic/disputes?')) return json({ items: [{ id: 'a' }, { id: 'b' }, { id: 'c' }], next_cursor: null })
    if (url.startsWith('/api/civic/analytics/heatmap')) return json(url.includes('from=') ? heatmapLive : heatmapView)
    if (url.startsWith('/api/civic/analytics/response-times?group_by=category')) return json(responseTimesCategory)
    if (url.startsWith('/api/civic/analytics/response-times')) return json(responseTimesCrew)
    if (url.startsWith('/api/civic/analytics/crew-ratings')) return json(crewRatings)
    return json({ type: 'about:blank', title: 'Not found', status: 404 }, 404)
  })
}

function renderPage(entry = '/analytics') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter([{ path: '/analytics', element: <AnalyticsPage /> }], { initialEntries: ['/start', entry], initialIndex: 1 })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: NOW })
  routeFetch()
  vi.stubGlobal('fetch', fetchMock)
  HEAT.forEach((v, i) => document.documentElement.style.setProperty(`--cp-heat-${i}`, v))
})
afterEach(() => {
  mapLoads = true
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  setLanguage('en')
})

const HEAT = ['rgb(254, 244, 230)', 'rgb(253, 176, 34)', 'rgb(247, 144, 9)', 'rgb(181, 71, 8)', 'rgb(122, 46, 14)']

describe('AnalyticsPage (P6-02)', () => {
  it('KPI row, heatmap, bars and ratings from the three endpoints; caption under the title', async () => {
    renderPage()
    expect(screen.getByRole('heading', { level: 1, name: 'Analytics' })).toBeInTheDocument()
    expect(screen.getByText('Figures update every 5 minutes.')).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getAllByTestId('kpi-value').map((v) => v.textContent)).toEqual(['6', '42.0min', '4.0★', '3']),
    )
    expect(await screen.findAllByTestId('cp-bar-row')).toHaveLength(2)
    expect(await screen.findByRole('table', { name: 'Crew ratings' })).toBeInTheDocument()
    expect(screen.getByText('© OpenStreetMap contributors', { exact: false })).toBeInTheDocument()

    // KPI: the view without anything; map: "open now" (no window) with the visible bbox.
    expect(heatCalls()).toContain('/api/civic/analytics/heatmap')
    expect(heatCalls()).toContain(`/api/civic/analytics/heatmap?${BBOX}`)
    expect(calls()).toContain(`/api/civic/analytics/response-times?group_by=crew&from=${FROM_30}&to=${TO}`)
    expect(calls()).toContain(`/api/civic/analytics/crew-ratings?from=${FROM_30}&to=${TO}`)
    expect(calls()).toContain('/api/civic/disputes?status=OPEN&limit=100')
    expect(calls()).toContain('/api/civic/categories?include_inactive=true')
    expect(screen.getByTestId('heatmap').querySelector('[data-source]')).toHaveAttribute('data-source', 'view')
  })

  it('heatmap layer: weight from open_count, ramp exactly --cp-heat-0..4 (transparent at 0), circles at high zoom', async () => {
    renderPage()
    await waitFor(() => expect(sources['civic-heatmap']).toEqual(heatmapView))
    const heat = layers['civic-heatmap-heat']!
    expect(heat.type).toBe('heatmap')
    expect(heat.paint['heatmap-weight']).toEqual(['interpolate', ['linear'], ['get', 'open_count'], 0, 0, 5, 1])
    expect(heat.paint['heatmap-color']).toEqual([
      'interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(0,0,0,0)', 0.2, HEAT[0], 0.4, HEAT[1], 0.6, HEAT[2], 0.8, HEAT[3], 1, HEAT[4],
    ])
    expect(layers['civic-heatmap-cells']!.type).toBe('circle')
    // Screen-reader alternative: the busiest cells as a list.
    const list = screen.getByRole('list', { name: 'Busiest areas' })
    expect(within(list).getAllByRole('listitem')[0]).toHaveTextContent('5 open defects near 30.044, 31.236')
  })

  it('period chips: 7 days → new from/to on bars and ratings; URL replaced, not pushed', async () => {
    const router = renderPage()
    await screen.findAllByTestId('cp-bar-row')
    await userEvent.click(within(screen.getByRole('group', { name: 'Period' })).getByRole('button', { name: '7 days' }))
    await waitFor(() =>
      expect(calls()).toContain(`/api/civic/analytics/response-times?group_by=crew&from=${FROM_7}&to=${TO}`),
    )
    expect(calls()).toContain(`/api/civic/analytics/crew-ratings?from=${FROM_7}&to=${TO}`)
    expect(router.state.location.search).toBe('?period=7')
    expect(router.state.historyAction).toBe('REPLACE')
  })

  it('map mode "Reported in N days" sends from/to (live); a category adds category_id', async () => {
    const router = renderPage('/analytics?period=7')
    await screen.findAllByTestId('cp-bar-row')
    await userEvent.click(within(screen.getByRole('group', { name: 'Map shows' })).getByRole('button', { name: 'Reported in 7 days' }))
    await waitFor(() => expect(heatCalls()).toContain(`/api/civic/analytics/heatmap?from=${FROM_7}&to=${TO}&${BBOX}`))
    await waitFor(() => expect(screen.getByTestId('heatmap').querySelector('[data-source]')).toHaveAttribute('data-source', 'live'))
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Category' }), 'Street lighting')
    await waitFor(() =>
      expect(heatCalls()).toContain(`/api/civic/analytics/heatmap?category_id=2&from=${FROM_7}&to=${TO}&${BBOX}`),
    )
    expect(router.state.location.search).toBe('?period=7&map=period&category=2')
    // Inactive categories are offered too (a retired category still names old rows).
    expect(within(screen.getByRole('combobox', { name: 'Category' })).getByRole('option', { name: 'Broken bench' })).toBeInTheDocument()
  })

  it('the heatmap does not wait for the map: without bounds it asks once with no bbox (shared with the KPI call)', async () => {
    mapLoads = false
    renderPage()
    const list = await screen.findByRole('list', { name: 'Busiest areas' })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
    expect(heatCalls()).toEqual(['/api/civic/analytics/heatmap'])
  })

  it('the window moves while the page stays open: every 5 min the to/from move and the view refetches', async () => {
    renderPage()
    await screen.findAllByTestId('cp-bar-row')
    const viewCalls = () => heatCalls().filter((u) => u === '/api/civic/analytics/heatmap').length
    const before = viewCalls()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5 * 60_000)
    })
    await waitFor(() =>
      expect(calls()).toContain('/api/civic/analytics/response-times?group_by=crew&from=2026-11-12T14%3A42%3A00Z&to=2026-12-12T14%3A42%3A00Z'),
    )
    expect(calls()).toContain('/api/civic/analytics/crew-ratings?from=2026-11-12T14%3A42%3A00Z&to=2026-12-12T14%3A42%3A00Z')
    await waitFor(() => expect(viewCalls()).toBeGreaterThan(before))
  })

  it('?group=category: bars named by category code, in category colours', async () => {
    renderPage('/analytics?group=category')
    const rows = await screen.findAllByTestId('cp-bar-row')
    expect(rows.map((r) => r.getAttribute('aria-label')?.split(':')[0])).toEqual(['Street lighting', 'Roads & pavement'])
    expect(calls()).toContain(`/api/civic/analytics/response-times?group_by=category&from=${FROM_30}&to=${TO}`)
  })

  it('reads correctly in Arabic (dir="rtl", Arabic labels)', async () => {
    setLanguage('ar')
    renderPage()
    expect(screen.getByRole('heading', { level: 1, name: 'التحليلات' })).toBeInTheDocument()
    expect(document.documentElement.dir).toBe('rtl')
    expect(await screen.findByText('تُحدَّث الأرقام كل 5 دقائق.')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'الفترة' })).getByRole('button', { name: '30 يومًا' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })
})
