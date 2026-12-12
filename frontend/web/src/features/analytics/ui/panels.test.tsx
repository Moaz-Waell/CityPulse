import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setLanguage } from '@/shared/i18n'
import { kpiValues } from '../model/mappers'
import {
  crewRatings,
  crews,
  emptyRatings,
  emptyTimes,
  heatmapView,
  json,
  problem422,
  problem503,
  responseTimesCrew,
} from '../test/fixtures'
import { CrewRatingsTable } from './CrewRatingsTable'
import { KpiRow } from './KpiRow'
import { ResponseTimesPanel } from './ResponseTimesPanel'

const window = { from: '2026-11-12T14:37:00Z', to: '2026-12-12T14:37:00Z' }
const fetchMock = vi.fn<typeof fetch>()
const calls = () => fetchMock.mock.calls.map(([u]) => String(u))

function wrap(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>)
}

beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  setLanguage('en')
})

describe('KpiRow (R2, R8)', () => {
  it('shows the four values with units, "Speed" under the rating and screen-reader sentences', () => {
    wrap(<KpiRow values={kpiValues({ heatmap: heatmapView, times: responseTimesCrew, ratings: crewRatings, openDisputes: 120 })} />)
    const values = screen.getAllByTestId('kpi-value').map((v) => v.textContent)
    expect(values).toEqual(['6', '42.0min', '4.0★', '99+'])
    expect(screen.getByTestId('kpi-secondary')).toHaveTextContent('Speed 5.0 ★')
    expect(screen.getByText('Median response time 42.0 minutes')).toHaveClass('sr-only')
    expect(screen.getByText('Average quality rating 4.0 of 5 stars, speed 5.0 of 5 stars')).toBeInTheDocument()
    expect(screen.getByText('Open defects: 6')).toBeInTheDocument()
    expect(screen.queryByText(/[+−-]\d+%/)).toBeNull() // no delta in M3
  })

  it('overall: null → "—", no unit, no speed line, "no data" for screen readers', () => {
    wrap(<KpiRow values={kpiValues({ times: emptyTimes, ratings: emptyRatings })} />)
    expect(screen.getAllByTestId('kpi-value').map((v) => v.textContent)).toEqual(['—', '—', '—', '—'])
    expect(screen.queryByTestId('kpi-secondary')).toBeNull()
    expect(screen.getByText('Median response time: no data')).toBeInTheDocument()
  })
})

describe('ResponseTimesPanel (R4, R6)', () => {
  it('success: bars by crew name sorted by p50, GET with group_by + window', async () => {
    fetchMock.mockResolvedValue(json(responseTimesCrew))
    wrap(<ResponseTimesPanel group="crew" onGroupChange={() => {}} window={window} crews={crews} categories={[]} />)
    const rows = await screen.findAllByTestId('cp-bar-row')
    expect(rows.map((r) => within(r).getByText(/Crew/).textContent)).toEqual(['Downtown Roads Crew', 'Nasr City Lighting Crew'])
    expect(within(rows[0]!).getByText('68.5 min')).toBeInTheDocument()
    expect(calls()[0]).toBe(
      '/api/civic/analytics/response-times?group_by=crew&from=2026-11-12T14%3A37%3A00Z&to=2026-12-12T14%3A37%3A00Z',
    )
  })

  it('switching to Category calls onGroupChange', async () => {
    fetchMock.mockResolvedValue(json(responseTimesCrew))
    const onGroupChange = vi.fn()
    wrap(<ResponseTimesPanel group="crew" onGroupChange={onGroupChange} window={window} crews={crews} categories={[]} />)
    await userEvent.click(within(screen.getByRole('group', { name: 'Group by' })).getByRole('button', { name: 'Category' }))
    expect(onGroupChange).toHaveBeenCalledWith('category')
  })

  it('empty period → "No resolved repairs in this period"', async () => {
    fetchMock.mockResolvedValue(json(emptyTimes))
    wrap(<ResponseTimesPanel group="crew" onGroupChange={() => {}} window={window} crews={crews} categories={[]} />)
    expect(await screen.findByText('No resolved repairs in this period')).toBeInTheDocument()
  })

  it('503: problem title, "Wait 5 s" with a disabled Try again, then Try again refetches', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    fetchMock.mockResolvedValueOnce(json(problem503, 503, { 'Retry-After': '5' }))
    fetchMock.mockResolvedValue(json(responseTimesCrew))
    wrap(<ResponseTimesPanel group="crew" onGroupChange={() => {}} window={window} crews={crews} categories={[]} />)
    expect(await screen.findByText('Service temporarily unavailable')).toBeInTheDocument()
    const wait = screen.getByTestId('retry-wait')
    expect(within(wait).getByRole('status')).toHaveTextContent('Wait 5 s, then try again.')
    expect(within(wait).getByRole('button', { name: 'Try again' })).toBeDisabled()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000)
    })
    expect(screen.queryByTestId('retry-wait')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findAllByTestId('cp-bar-row')).toHaveLength(2)
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('422: problem title and detail, no Try again (not retryable)', async () => {
    fetchMock.mockResolvedValue(json(problem422, 422))
    wrap(<ResponseTimesPanel group="crew" onGroupChange={() => {}} window={window} crews={crews} categories={[]} />)
    expect(await screen.findByText('Request validation failed')).toBeInTheDocument()
    expect(screen.getByText('The window may not be longer than 90 days.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
  })

  it('renders right-to-left in Arabic with Arabic labels', async () => {
    setLanguage('ar')
    fetchMock.mockResolvedValue(json(responseTimesCrew))
    wrap(<ResponseTimesPanel group="crew" onGroupChange={() => {}} window={window} crews={crews} categories={[]} />)
    expect(await screen.findByRole('heading', { name: 'أزمنة الاستجابة' })).toBeInTheDocument()
    expect(document.documentElement.dir).toBe('rtl')
    expect((await screen.findAllByTestId('cp-bar-row'))[0]).toHaveTextContent('68.5 د')
  })
})

describe('CrewRatingsTable (R5)', () => {
  it('crew names, 2-decimal stars, sortable columns (default quality ↓)', async () => {
    fetchMock.mockResolvedValue(json(crewRatings))
    wrap(<CrewRatingsTable window={window} crews={crews} />)
    const table = await screen.findByRole('table', { name: 'Crew ratings' })
    const firstCells = () => within(table).getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0]!.textContent)
    expect(firstCells()).toEqual(['Nasr City Lighting Crew', 'Downtown Roads Crew'])
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('4.50')
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('4.25')
    await userEvent.click(within(table).getByRole('button', { name: /Speed ★/ }))
    expect(firstCells()).toEqual(['Nasr City Lighting Crew', 'Downtown Roads Crew'])
    await userEvent.click(within(table).getByRole('button', { name: /Speed ★/ }))
    expect(firstCells()).toEqual(['Downtown Roads Crew', 'Nasr City Lighting Crew'])
    expect(calls()[0]).toBe('/api/civic/analytics/crew-ratings?from=2026-11-12T14%3A37%3A00Z&to=2026-12-12T14%3A37%3A00Z')
  })

  it('empty → "No ratings in this period"', async () => {
    fetchMock.mockResolvedValue(json(emptyRatings))
    wrap(<CrewRatingsTable window={window} crews={crews} />)
    await waitFor(() => expect(screen.getByText('No ratings in this period')).toBeInTheDocument())
  })
})
