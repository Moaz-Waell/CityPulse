import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { CpToaster, useToastStore } from '@/shared/design-system'
import { categories, crews, detail, item, json, page, problem, TICKET_ID, workOrder, zones } from '../test/fixtures'

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children: ReactNode }) => <div data-testid="maplibre">{children}</div>,
  AttributionControl: () => null,
  NavigationControl: () => null,
  Marker: ({ children }: { children: ReactNode }) => <div data-testid="ticket-marker">{children}</div>,
}))

const { TriageQueue } = await import('./TriageQueue')

type Handler = (init: RequestInit | undefined) => Response | Promise<Response>
const fetchMock = vi.fn<typeof fetch>()
const calls = () => fetchMock.mock.calls.map(([url, init]) => ({ url: String(url), method: init?.method ?? 'GET', body: init?.body }))
const listCalls = () => calls().filter((c) => c.url.startsWith('/api/civic/tickets?'))
const posts = (suffix: string) => calls().filter((c) => c.method === 'POST' && c.url.endsWith(suffix))
const detailCalls = () => calls().filter((c) => c.url === `/api/civic/tickets/${TICKET_ID}`)

function routeFetch(over: Record<string, Handler> = {}) {
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    const path = url.split('?')[0]!
    const handler = over[`${method} ${path}`] ?? over[`${method} ${url}`]
    if (handler) return handler(init)
    if (url === '/api/civic/categories') return json(categories)
    if (url === '/api/civic/zones') return json(zones)
    if (url === '/api/civic/crews') return json(crews)
    if (url.startsWith('/api/civic/tickets?')) return json(page([item()]))
    if (path === `/api/civic/tickets/${TICKET_ID}`) return json(detail())
    return json({ type: 'about:blank', title: 'Not found', status: 404 }, 404)
  })
}

function renderQueue(path = '/triage') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } })
  const router = createMemoryRouter([{ path: '/triage', element: <TriageQueue /> }], { initialEntries: [path] })
  render(
    <QueryClientProvider client={client}>
      <CpToaster>
        <RouterProvider router={router} />
      </CpToaster>
    </QueryClientProvider>,
  )
  return { router, client }
}

const search = (router: ReturnType<typeof renderQueue>['router']) => new URLSearchParams(router.state.location.search)
const lastQuery = () => new URL(listCalls().at(-1)!.url, 'http://x').searchParams
const toastTitle = () => useToastStore.getState().current?.title

async function openDrawer(path = `/triage?ticket=${TICKET_ID}`) {
  const utils = renderQueue(path)
  await screen.findByTestId('triage-drawer')
  await waitFor(() => expect(screen.getByText('Near the metro exit', { selector: 'dd' })).toBeInTheDocument())
  return utils
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useSession.getState().setSession({
    accessToken: 'access',
    refreshToken: 'refresh',
    user: { id: 'mona', fullName: 'Mona Manager', role: 'MANAGER', kycStatus: 'VERIFIED' },
  })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  vi.useRealTimers()
  act(() => useToastStore.getState().dismiss())
  useSession.getState().clear()
})

describe('triage queue (R1)', () => {
  it('New tab asks for SUBMITTED, 50 per page; the row shows ref, category by code, zone and age', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-12-10T12:00:00Z'))
    routeFetch()
    renderQueue()
    const open = await screen.findByTestId(`triage-open-${TICKET_ID}`)
    expect(open).toHaveTextContent('CP-7C3F4C6C')
    expect(open).toHaveClass('font-mono')
    expect(lastQuery().toString()).toBe('status=SUBMITTED&limit=50')
    const row = open.closest('tr')!
    expect(within(row).getByText('Roads & pavement')).toBeInTheDocument()
    expect(within(row).getByText('Medium')).toBeInTheDocument()
    expect(within(row).getByText('Submitted')).toBeInTheDocument()
    expect(within(row).getByText('Downtown')).toBeInTheDocument()
    expect(within(row).getByText('3 h')).toHaveClass('tnum')
  })

  it.each([
    ['triage-tab-triaged', 'triaged', 'TRIAGED'],
    ['triage-tab-reopened', 'reopened', 'REOPENED'],
    ['triage-tab-assigned', 'assigned', 'ASSIGNED'],
  ])('%s → ?tab=%s and status=%s', async (testId, tab, status) => {
    routeFetch()
    const { router } = renderQueue()
    await screen.findByTestId(`triage-open-${TICKET_ID}`)
    const user = userEvent.setup()
    await user.click(screen.getByTestId(testId))
    expect(search(router).get('tab')).toBe(tab)
    await waitFor(() => expect(lastQuery().get('status')).toBe(status))
  })

  it('opens the tab named in the URL (the "Go to Triage" link)', async () => {
    routeFetch()
    renderQueue('/triage?tab=reopened')
    await waitFor(() => expect(lastQuery().get('status')).toBe('REOPENED'))
    expect(screen.getByTestId('triage-tab-reopened')).toHaveAttribute('aria-selected', 'true')
  })

  it('category and zone filters go to the URL and the request', async () => {
    routeFetch()
    const { router } = renderQueue()
    await screen.findByTestId(`triage-open-${TICKET_ID}`)
    const user = userEvent.setup()
    await user.selectOptions(screen.getByTestId('triage-filter-category'), '2')
    await user.selectOptions(screen.getByTestId('triage-filter-zone'), '1')
    expect(search(router).get('category')).toBe('2')
    expect(search(router).get('zone')).toBe('1')
    await waitFor(() => expect(lastQuery().get('category_id')).toBe('2'))
    expect(lastQuery().get('zone_id')).toBe('1')
    // The filter shows the category label by code; an unknown code shows the API name.
    expect(within(screen.getByTestId('triage-filter-category')).getByText('Bridges')).toBeInTheDocument()
  })

  it('"Load more" follows next_cursor', async () => {
    const second = item({ id: '0a2b3c4d-2222-4000-8000-000000000002' })
    routeFetch({
      'GET /api/civic/tickets': (init) => {
        void init
        const last = fetchMock.mock.calls.at(-1)![0] as string
        return json(last.includes('cursor=c1') ? page([second]) : page([item()], 'c1'))
      },
    })
    renderQueue()
    const more = await screen.findByTestId('triage-load-more')
    await userEvent.setup().click(more)
    expect(await screen.findByTestId(`triage-open-${second.id}`)).toBeInTheDocument()
    expect(lastQuery().get('cursor')).toBe('c1')
    expect(screen.queryByTestId('triage-load-more')).toBeNull()
  })

  it('a row is reachable with Tab and opens the drawer with Enter', async () => {
    routeFetch()
    const { router } = renderQueue()
    const open = await screen.findByTestId(`triage-open-${TICKET_ID}`)
    open.focus()
    const user = userEvent.setup()
    await user.keyboard('{Enter}')
    expect(search(router).get('ticket')).toBe(TICKET_ID)
    expect(await screen.findByTestId('triage-drawer')).toBeInTheDocument()
  })
})

describe('drawer (R1)', () => {
  it('shows the facts, a small map with a marker, photos and history', async () => {
    routeFetch()
    await openDrawer()
    expect(screen.getByTestId('ticket-marker')).toBeInTheDocument()
    expect(screen.getByAltText('Photo 1 of ticket CP-7C3F4C6C')).toBeInTheDocument()
    expect(screen.getByText('Reported', { selector: 'span' })).toBeInTheDocument()
  })

  it('free text (landmark, history note) takes its own direction (dir="auto") in an RTL page', async () => {
    const base = detail('TRIAGED')
    const history = [
      ...base.history,
      { from_status: 'SUBMITTED', to_status: 'TRIAGED', actor_role: 'MANAGER', reason: 'Deep pothole.', changed_at: '2026-12-10T09:05:00Z' },
    ]
    routeFetch({ [`GET /api/civic/tickets/${TICKET_ID}`]: () => json({ ...base, history }) })
    await openDrawer()
    expect(screen.getByText('Near the metro exit')).toHaveAttribute('dir', 'auto')
    expect(screen.getByText('Deep pothole.')).toHaveAttribute('dir', 'auto')
  })

  it.each([
    ['SUBMITTED', ['triage', 'reject', 'assign']],
    ['TRIAGED', ['reject', 'assign']],
    ['REOPENED', ['assign']],
    ['ASSIGNED', ['reassign']],
    ['IN_PROGRESS', []],
  ] as const)('%s shows the actions %j', async (status, actions) => {
    routeFetch({ [`GET /api/civic/tickets/${TICKET_ID}`]: () => json(detail(status)) })
    await openDrawer()
    for (const a of ['triage', 'reject', 'assign', 'reassign']) {
      const button = screen.queryByTestId(`triage-action-${a}`)
      if ((actions as readonly string[]).includes(a)) expect(button).toBeInTheDocument()
      else expect(button).toBeNull()
    }
  })

  it('refetches the ticket once when a photo fails, then shows "Photo not available"', async () => {
    let n = 0
    routeFetch({ [`GET /api/civic/tickets/${TICKET_ID}`]: () => json(detail('SUBMITTED', {}, `v${++n}`)) })
    await openDrawer()
    fireEvent.error(screen.getByAltText('Photo 1 of ticket CP-7C3F4C6C'))
    await waitFor(() => expect(detailCalls()).toHaveLength(2))
    await waitFor(() => expect(screen.getByAltText('Photo 1 of ticket CP-7C3F4C6C').getAttribute('src')).toContain('v2'))
    fireEvent.error(screen.getByAltText('Photo 1 of ticket CP-7C3F4C6C'))
    expect(await screen.findByText('Photo not available')).toBeInTheDocument()
    expect(detailCalls()).toHaveLength(2)
  })
})

describe('triage and reject dialogs (R2)', () => {
  it('triage sends the chosen severity and the trimmed note, then toasts and refetches', async () => {
    routeFetch({ [`POST /api/civic/tickets/${TICKET_ID}/triage`]: () => json(detail('TRIAGED')) })
    await openDrawer()
    const before = listCalls().length
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-triage'))
    expect(screen.getByTestId('triage-severity-MEDIUM')).toBeChecked()
    await user.click(screen.getByTestId('triage-severity-HIGH'))
    await user.type(screen.getByTestId('triage-note'), '  Deep pothole  ')
    expect(screen.getByText('16 / 500')).toBeInTheDocument()
    await user.click(screen.getByTestId('triage-submit'))
    await waitFor(() => expect(posts('/triage')).toHaveLength(1))
    expect(JSON.parse(String(posts('/triage')[0]!.body))).toEqual({ severity: 'HIGH', note: 'Deep pothole' })
    await waitFor(() => expect(toastTitle()).toBe('CP-7C3F4C6C triaged as High'))
    await waitFor(() => expect(listCalls().length).toBeGreaterThan(before))
    expect(screen.queryByTestId('triage-dialog')).toBeNull()
  })

  it('triage without a note sends only the severity', async () => {
    routeFetch({ [`POST /api/civic/tickets/${TICKET_ID}/triage`]: () => json(detail('TRIAGED')) })
    await openDrawer()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-triage'))
    await user.click(screen.getByTestId('triage-submit'))
    await waitFor(() => expect(posts('/triage')).toHaveLength(1))
    expect(JSON.parse(String(posts('/triage')[0]!.body))).toEqual({ severity: 'MEDIUM' })
  })

  it('reject needs a reason and sends it trimmed with a filled danger button', async () => {
    routeFetch({ [`POST /api/civic/tickets/${TICKET_ID}/reject`]: () => json(detail('REJECTED')) })
    await openDrawer()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-reject'))
    const submit = screen.getByTestId('reject-submit')
    expect(submit).toBeDisabled()
    expect(submit).toHaveAttribute('data-variant', 'danger')
    await user.type(screen.getByTestId('reject-reason'), '   ')
    expect(submit).toBeDisabled()
    await user.type(screen.getByTestId('reject-reason'), 'Duplicate of CP-11111111 ')
    await user.click(submit)
    await waitFor(() => expect(posts('/reject')).toHaveLength(1))
    expect(JSON.parse(String(posts('/reject')[0]!.body))).toEqual({ reason: 'Duplicate of CP-11111111' })
    await waitFor(() => expect(toastTitle()).toBe('CP-7C3F4C6C rejected'))
  })

  it('a 503 shows "Wait N s" (Retry-After) and keeps submit disabled', async () => {
    routeFetch({
      [`POST /api/civic/tickets/${TICKET_ID}/triage`]: () =>
        json(problem(503, 'SERVICE_UNAVAILABLE'), 503, { 'Retry-After': '5' }),
    })
    await openDrawer()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-triage'))
    await user.click(screen.getByTestId('triage-submit'))
    await waitFor(() => expect(screen.getByTestId('triage-submit')).toHaveTextContent('Wait 5 s'))
    expect(screen.getByTestId('triage-submit')).toBeDisabled()
    expect(screen.getByTestId('triage-problem')).toHaveTextContent('The service is busy. Wait 5 s, then try again.')
  })
})

describe('assign / reassign dialog (R3)', () => {
  it('lists Suggested crews first, inactive disabled, and assigns with crew_id', async () => {
    routeFetch({
      [`POST /api/civic/tickets/${TICKET_ID}/assignments`]: () =>
        json({ ...workOrder(1), ticket_id: TICKET_ID, ticket_status: 'ASSIGNED' }, 201),
    })
    await openDrawer()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-assign'))
    await screen.findByTestId('assign-crew-1')
    const dialog = screen.getByTestId('assign-dialog')
    const order = within(dialog)
      .getAllByTestId(/^assign-crew-/)
      .map((el) => el.dataset.testid)
    expect(order).toEqual(['assign-crew-1', 'assign-crew-6', 'assign-crew-5', 'assign-crew-2', 'assign-crew-7'])
    expect(within(screen.getByTestId('assign-crew-1')).getByText('Suggested')).toBeInTheDocument()
    expect(within(screen.getByTestId('assign-crew-7')).getByText('Inactive')).toBeInTheDocument()
    expect(within(screen.getByTestId('assign-crew-7')).getByRole('radio')).toBeDisabled()
    expect(screen.getByTestId('assign-submit')).toBeDisabled()
    await user.click(within(screen.getByTestId('assign-crew-1')).getByRole('radio'))
    await user.click(screen.getByTestId('assign-submit'))
    await waitFor(() => expect(posts('/assignments')).toHaveLength(1))
    expect(JSON.parse(String(posts('/assignments')[0]!.body))).toEqual({ crew_id: 1 })
    await waitFor(() => expect(toastTitle()).toBe('Assigned to Downtown Roads Crew'))
  })

  it('on an ASSIGNED ticket reads Reassign and marks the ACTIVE crew Current (disabled)', async () => {
    routeFetch({ [`GET /api/civic/tickets/${TICKET_ID}`]: () => json(detail('ASSIGNED', { work_order: workOrder(1) })) })
    await openDrawer()
    expect(await screen.findByText('Downtown Roads Crew', { selector: 'dd' })).toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-reassign'))
    const current = await screen.findByTestId('assign-crew-1')
    expect(within(current).getByText('Current')).toBeInTheDocument()
    expect(within(current).getByRole('radio')).toBeDisabled()
    expect(screen.getByRole('dialog', { name: 'Reassign CP-7C3F4C6C' })).toBeInTheDocument()
    expect(screen.getByTestId('assign-submit')).toHaveTextContent('Reassign')
  })

  it('on a REOPENED ticket the old (COMPLETED) crew can be picked again', async () => {
    routeFetch({
      [`GET /api/civic/tickets/${TICKET_ID}`]: () => json(detail('REOPENED', { work_order: workOrder(1, 'COMPLETED') })),
    })
    await openDrawer()
    await userEvent.setup().click(screen.getByTestId('triage-action-assign'))
    const crew = await screen.findByTestId('assign-crew-1')
    expect(within(crew).queryByText('Current')).toBeNull()
    expect(within(crew).getByRole('radio')).toBeEnabled()
  })

  async function assignFails(body: unknown, status: number) {
    routeFetch({ [`POST /api/civic/tickets/${TICKET_ID}/assignments`]: () => json(body, status) })
    await openDrawer()
    const user = userEvent.setup()
    await user.click(screen.getByTestId('triage-action-assign'))
    await user.click(within(await screen.findByTestId('assign-crew-1')).getByRole('radio'))
    await user.click(screen.getByTestId('assign-submit'))
    await waitFor(() => expect(posts('/assignments')).toHaveLength(1))
  }

  it('409 ACTIVE_WORK_ORDER_EXISTS → "A crew is already working on this ticket" + reload', async () => {
    await assignFails(problem(409, 'ACTIVE_WORK_ORDER_EXISTS'), 409)
    expect(await screen.findByTestId('triage-problem')).toHaveTextContent('A crew is already working on this ticket')
    await waitFor(() => expect(detailCalls().length).toBeGreaterThan(1))
  })

  it('422 CREW_INACTIVE → "This crew is inactive" + crews reloaded', async () => {
    await assignFails(problem(422, 'CREW_INACTIVE'), 422)
    expect(await screen.findByTestId('triage-problem')).toHaveTextContent('This crew is inactive')
    await waitFor(() => expect(calls().filter((c) => c.url === '/api/civic/crews').length).toBeGreaterThan(1))
  })

  it('409 TICKET_INVALID_TRANSITION → reload + "This ticket changed — refreshed", dialog closed', async () => {
    await assignFails(problem(409, 'TICKET_INVALID_TRANSITION', { current_status: 'EN_ROUTE' }), 409)
    await waitFor(() => expect(toastTitle()).toBe('This ticket changed — refreshed'))
    expect(screen.queryByTestId('assign-dialog')).toBeNull()
    await waitFor(() => expect(detailCalls().length).toBeGreaterThan(1))
  })

  it('any other problem shows its plain-language detail', async () => {
    await assignFails(problem(422, 'VALIDATION_FAILED'), 422)
    expect(await screen.findByTestId('triage-problem')).toHaveTextContent('VALIDATION_FAILED detail')
  })
})
