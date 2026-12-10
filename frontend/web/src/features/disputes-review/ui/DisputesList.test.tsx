import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { CpToaster, useToastStore } from '@/shared/design-system'
import { categories, crews, dispute, DISPUTE_ID, json, page, problem } from '../test/fixtures'
import { DisputesList } from './DisputesList'

type Handler = (url: string) => Response | Promise<Response>
const fetchMock = vi.fn<typeof fetch>()
const calls = () => fetchMock.mock.calls.map(([url, init]) => ({ url: String(url), method: init?.method ?? 'GET', body: init?.body }))
const listCalls = () => calls().filter((c) => c.url.startsWith('/api/civic/disputes?'))
const decisionCalls = () => calls().filter((c) => c.method === 'POST')

function routeFetch(over: { list?: Handler; decision?: Handler } = {}) {
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input)
    if (url === '/api/civic/categories') return json(categories)
    if (url === '/api/civic/crews') return json(crews)
    if (url.startsWith('/api/civic/disputes?')) return over.list?.(url) ?? json(page([dispute()]))
    if (init?.method === 'POST' && url === `/api/civic/disputes/${DISPUTE_ID}/decision`) {
      return over.decision?.(url) ?? json({ ...dispute(), status: 'ACCEPTED' })
    }
    return json({ type: 'about:blank', title: 'Not found', status: 404 }, 404)
  })
}

function renderList(path = '/disputes') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } })
  const router = createMemoryRouter(
    [
      { path: '/disputes', element: <DisputesList /> },
      { path: '/triage', element: <p>triage page</p> },
    ],
    { initialEntries: [path] },
  )
  render(
    <QueryClientProvider client={client}>
      <CpToaster>
        <RouterProvider router={router} />
      </CpToaster>
    </QueryClientProvider>,
  )
  return { router, client }
}

const toast = () => useToastStore.getState().current

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  useSession.getState().setSession({
    accessToken: 'a',
    refreshToken: 'r',
    user: { id: 'mona', fullName: 'Mona', role: 'MANAGER', kycStatus: 'VERIFIED' },
  })
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  act(() => useToastStore.getState().dismiss())
  useSession.getState().clear()
})

describe('disputes list (R5)', () => {
  it('asks for OPEN disputes, 20 per page, and renders the card with 3 photo panes', async () => {
    routeFetch()
    renderList()
    const card = await screen.findByTestId(`dispute-card-${DISPUTE_ID}`)
    expect(new URL(listCalls()[0]!.url, 'http://x').searchParams.toString()).toBe('status=OPEN&limit=20')
    expect(within(card).getByText('CP-7C3F4C6C')).toHaveClass('font-mono')
    expect(within(card).getByText('Roads & pavement')).toBeInTheDocument()
    expect(await within(card).findByText('Downtown Roads Crew')).toBeInTheDocument()
    expect(within(card).getByText('Disputed')).toBeInTheDocument()
    expect(within(card).getByTestId('cp-before-after')).toHaveAttribute('data-panes', '3')
    expect(within(within(card).getByTestId('cp-before-after-pane-before')).getAllByRole('img')).toHaveLength(2)
    expect(within(within(card).getByTestId('cp-before-after-pane-after')).getAllByRole('img')).toHaveLength(1)
    expect(within(within(card).getByTestId('cp-before-after-pane-dispute')).getAllByRole('img')).toHaveLength(1)
    expect(within(card).getByText("Citizen's photo")).toBeInTheDocument()
  })

  it('shows the reason as plain text (never HTML) and no presigned URL as text', async () => {
    routeFetch()
    renderList()
    const card = await screen.findByTestId(`dispute-card-${DISPUTE_ID}`)
    expect(within(card).getByText('<b>The hole is back</b> after one day')).toBeInTheDocument()
    expect(card.querySelector('b')).toBeNull()
    expect(card.textContent).not.toContain('X-Amz')
  })

  it('free text (citizen reason, decision reason) takes its own direction (dir="auto") in an RTL page', async () => {
    routeFetch({ list: () => json(page([dispute({ status: 'REJECTED', decision_reason: 'Repair verified on site.' })])) })
    renderList('/disputes?status=REJECTED')
    const card = await screen.findByTestId(`dispute-card-${DISPUTE_ID}`)
    expect(within(card).getByText('<b>The hole is back</b> after one day')).toHaveAttribute('dir', 'auto')
    expect(within(card).getByText('Repair verified on site.')).toHaveAttribute('dir', 'auto')
  })

  it('a missing dispute photo shows "Photo not available"', async () => {
    routeFetch({ list: () => json(page([dispute({ photos: { ...dispute().photos, dispute: null } })])) })
    renderList()
    const pane = await screen.findByTestId('cp-before-after-pane-dispute')
    expect(within(pane).getByText('Photo not available')).toBeInTheDocument()
    expect(within(pane).queryByRole('img')).toBeNull()
  })

  it('refetches the list once on an image error, then shows "Photo not available"', async () => {
    let n = 0
    routeFetch({ list: () => json(page([dispute({}, `v${++n}`)])) })
    renderList()
    await screen.findByTestId(`dispute-card-${DISPUTE_ID}`)
    fireEvent.error(screen.getByAltText('After (crew) — photo 1'))
    await waitFor(() => expect(listCalls()).toHaveLength(2))
    await waitFor(() => expect(screen.getByAltText('After (crew) — photo 1').getAttribute('src')).toContain('v2'))
    fireEvent.error(screen.getByAltText('After (crew) — photo 1'))
    // A different photo failing later does not refetch again either.
    fireEvent.error(screen.getByAltText("Citizen's photo — photo 1"))
    const after = screen.getByTestId('cp-before-after-pane-after')
    expect(await within(after).findByText('Photo not available')).toBeInTheDocument()
    expect(within(screen.getByTestId('cp-before-after-pane-dispute')).getByText('Photo not available')).toBeInTheDocument()
    expect(listCalls()).toHaveLength(2)
  })

  it('filter chips ask for ACCEPTED / REJECTED; decided cards show the decision, no Decide button', async () => {
    routeFetch({
      list: (url) =>
        url.includes('status=REJECTED')
          ? json(page([dispute({ status: 'REJECTED', decision_reason: 'Repair verified on site' })]))
          : json(page([dispute()])),
    })
    const { router } = renderList()
    await screen.findByTestId(`dispute-decide-${DISPUTE_ID}`)
    const user = userEvent.setup()
    await user.click(screen.getByTestId('disputes-filter-REJECTED'))
    expect(new URLSearchParams(router.state.location.search).get('status')).toBe('REJECTED')
    expect(await screen.findByText('Repair verified on site')).toBeInTheDocument()
    expect(screen.queryByTestId(`dispute-decide-${DISPUTE_ID}`)).toBeNull()
    expect(screen.getByTestId('disputes-filter-REJECTED')).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByTestId('disputes-filter-ACCEPTED'))
    await waitFor(() => expect(listCalls().at(-1)!.url).toContain('status=ACCEPTED'))
  })

  it('"Load more" follows next_cursor', async () => {
    const second = dispute({ id: '9999deb1-13b7-40e0-a3f5-0517bc8312a4' })
    routeFetch({ list: (url) => json(url.includes('cursor=c1') ? page([second]) : page([dispute()], 'c1')) })
    renderList()
    await userEvent.setup().click(await screen.findByTestId('disputes-load-more'))
    expect(await screen.findByTestId(`dispute-card-${second.id}`)).toBeInTheDocument()
    expect(listCalls().at(-1)!.url).toContain('cursor=c1')
  })

  it('opens a photo full size and Esc closes it', async () => {
    routeFetch()
    renderList()
    await screen.findByTestId(`dispute-card-${DISPUTE_ID}`)
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: "Open Citizen's photo — photo 1" }))
    expect(await screen.findByRole('dialog', { name: "Citizen's photo" })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})

describe('decision dialog (R6)', () => {
  async function decide(choice: 'accept' | 'reject', reason = '  Crew to redo the patch  ') {
    const user = userEvent.setup()
    await user.click(await screen.findByTestId(`dispute-decide-${DISPUTE_ID}`))
    const dialog = await screen.findByTestId('decision-dialog')
    expect(within(dialog).getByText('The ticket goes back to Triage → Reopened so you can assign a crew')).toBeInTheDocument()
    expect(within(dialog).getByText('The citizen is told the ticket is closed')).toBeInTheDocument()
    const submit = screen.getByTestId('decision-submit')
    expect(submit).toBeDisabled()
    await user.click(screen.getByTestId(`decision-${choice}`))
    expect(submit).toBeDisabled() // reason still empty
    await user.type(screen.getByTestId('decision-reason'), reason)
    await user.click(submit)
    return user
  }

  it('Accept sends ACCEPT + trimmed reason, toasts with "Go to Triage", refetches list and badge', async () => {
    // After the decision the OPEN list no longer holds the dispute: the card (and its dialog) unmount.
    routeFetch({ list: () => json(page(decisionCalls().length > 0 ? [] : [dispute()])) })
    const { router, client } = renderList()
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    await decide('accept')
    await waitFor(() => expect(decisionCalls()).toHaveLength(1))
    expect(JSON.parse(String(decisionCalls()[0]!.body))).toEqual({ decision: 'ACCEPT', reason: 'Crew to redo the patch' })
    await waitFor(() => expect(toast()?.title).toBe('Dispute accepted — CP-7C3F4C6C reopened'))
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['civic', 'disputes'] })
    await waitFor(() => expect(listCalls().length).toBeGreaterThan(1))
    await waitFor(() => expect(screen.queryByTestId(`dispute-card-${DISPUTE_ID}`)).toBeNull())
    // jsdom lacks pointer capture (Radix toast swipe): a plain click, as in CpToast.test.tsx.
    act(() => screen.getByRole('button', { name: 'Go to Triage' }).click())
    expect(router.state.location.pathname).toBe('/triage')
    expect(router.state.location.search).toBe('?tab=reopened')
  })

  it('Reject sends REJECT and toasts "closed" without a link', async () => {
    routeFetch({ decision: () => json({ ...dispute(), status: 'REJECTED' }) })
    renderList()
    await decide('reject', 'Repair verified on site')
    await waitFor(() => expect(decisionCalls()).toHaveLength(1))
    expect(JSON.parse(String(decisionCalls()[0]!.body))).toEqual({ decision: 'REJECT', reason: 'Repair verified on site' })
    await waitFor(() => expect(toast()?.title).toBe('Dispute rejected — CP-7C3F4C6C closed'))
    expect(toast()?.action).toBeUndefined()
  })

  it('409 DISPUTE_ALREADY_DECIDED → reload + "Another manager already decided this dispute"', async () => {
    routeFetch({ decision: () => json(problem(409, 'DISPUTE_ALREADY_DECIDED'), 409) })
    renderList()
    await decide('accept')
    await waitFor(() => expect(toast()?.title).toBe('Another manager already decided this dispute'))
    expect(screen.queryByTestId('decision-dialog')).toBeNull()
    await waitFor(() => expect(listCalls().length).toBeGreaterThan(1))
  })

  it('a 503 keeps the dialog open with "Wait N s" on the button', async () => {
    routeFetch({ decision: () => json(problem(503, 'SERVICE_UNAVAILABLE'), 503, { 'Retry-After': '7' }) })
    renderList()
    await decide('reject')
    await waitFor(() => expect(screen.getByTestId('decision-submit')).toHaveTextContent('Wait 7 s'))
    expect(screen.getByTestId('decision-submit')).toBeDisabled()
    expect(screen.getByTestId('disputes-problem')).toHaveTextContent('The service is busy')
  })
})
