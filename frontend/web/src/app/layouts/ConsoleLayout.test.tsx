import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type Role, useSession } from '@/shared/auth/session'
import { CpToaster, useToastStore } from '@/shared/design-system'
import { setLanguage } from '@/shared/i18n'
import { DisputesList } from '@/features/disputes-review'
// Test-only fixtures (P5-02 report §10 shape); production code reaches the feature via index.ts.
/* eslint-disable boundaries/dependencies */
import type { DisputeItem } from '@/features/disputes-review/api/disputesApi'
import { dispute, DISPUTE_ID } from '@/features/disputes-review/test/fixtures'
/* eslint-enable boundaries/dependencies */
import { ConsoleLayout } from './ConsoleLayout'

const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
const fetchMock = vi.fn<typeof fetch>()
const disputeCalls = () => fetchMock.mock.calls.map(([u]) => String(u)).filter((u) => u.startsWith('/api/civic/disputes'))

/** Minimal open dispute: the badge only reads `id` and `ticket_id`. */
const open = (n: number) => ({
  id: `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`,
  ticket_id: `7c3f4c6c-${String(n).padStart(4, '0')}-4cf4-8acc-c1e4173dc9ea`,
})
let items: { id: string; ticket_id: string }[] = []

function signIn(role: Role, id = `id-${role}`) {
  useSession.getState().setSession({
    accessToken: 'a',
    refreshToken: 'r',
    user: { id, fullName: role, role, kycStatus: 'VERIFIED' },
  })
}

function renderLayout() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(
    [
      {
        element: <ConsoleLayout />,
        children: [
          { path: '/civic', element: <p>civic</p> },
          { path: '/disputes', element: <p>disputes page</p> },
        ],
      },
    ],
    { initialEntries: ['/civic'] },
  )
  render(
    <QueryClientProvider client={client}>
      <CpToaster>
        <RouterProvider router={router} />
      </CpToaster>
    </QueryClientProvider>,
  )
  const badgeQuery = () => client.getQueryCache().find({ queryKey: ['civic', 'disputes', { scope: 'badge' }] })
  const poll = () => act(async () => void (await client.refetchQueries({ queryKey: ['civic', 'disputes'] })))
  return { router, client, badgeQuery, poll }
}

beforeEach(() => {
  items = []
  fetchMock.mockImplementation(async () => json({ items, next_cursor: null }))
  vi.stubGlobal('fetch', fetchMock)
})
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  act(() => useToastStore.getState().dismiss())
  useSession.getState().clear()
})

describe('disputes badge in the console nav (R7, D-M3-31)', () => {
  it('MANAGER: polls GET /disputes?status=OPEN&limit=100 every 30 s, paused in a hidden tab', async () => {
    items = [open(1), open(2), open(3)]
    signIn('MANAGER')
    const { badgeQuery } = renderLayout()
    const badge = await screen.findByTestId('nav-disputes-badge')
    expect(badge).toHaveTextContent('3')
    expect(badge).toHaveAccessibleName('3 open disputes')
    expect(disputeCalls()[0]).toBe('/api/civic/disputes?status=OPEN&limit=100')
    const options = badgeQuery()!.options as { refetchInterval?: unknown; refetchIntervalInBackground?: unknown }
    expect(options.refetchInterval).toBe(30_000)
    expect(options.refetchIntervalInBackground).toBe(false)
  })

  it('caps the count at 99+ and says "1 open dispute" for one', async () => {
    items = Array.from({ length: 100 }, (_, i) => open(i + 1))
    signIn('MANAGER')
    const { poll } = renderLayout()
    expect(await screen.findByTestId('nav-disputes-badge')).toHaveTextContent('99+')
    expect(screen.getByTestId('nav-disputes-badge')).toHaveAccessibleName('100 open disputes')
    items = [open(1)]
    await poll()
    await waitFor(() => expect(screen.getByTestId('nav-disputes-badge')).toHaveAccessibleName('1 open dispute'))
  })

  it('shows no badge for 0 open disputes', async () => {
    signIn('MANAGER')
    renderLayout()
    await waitFor(() => expect(disputeCalls()).toHaveLength(1))
    expect(screen.queryByTestId('nav-disputes-badge')).toBeNull()
  })

  it('toasts "New dispute on CP-…" once per new id (never for the first load); Review opens /disputes', async () => {
    items = [open(1)]
    signIn('MANAGER')
    const { router, poll } = renderLayout()
    await screen.findByTestId('nav-disputes-badge')
    expect(useToastStore.getState().current).toBeNull()

    items = [open(2), open(1)]
    await poll()
    await waitFor(() => expect(useToastStore.getState().current?.title).toBe('New dispute on CP-7C3F4C6C'))
    act(() => useToastStore.getState().dismiss())

    await poll()
    await waitFor(() => expect(screen.getByTestId('nav-disputes-badge')).toHaveTextContent('2'))
    expect(useToastStore.getState().current).toBeNull()

    items = [open(3), open(2), open(1)]
    await poll()
    await waitFor(() => expect(useToastStore.getState().current?.title).toBe('New dispute on CP-7C3F4C6C'))
    // jsdom lacks pointer capture (Radix toast swipe): a plain click.
    act(() => screen.getByRole('button', { name: 'Review' }).click())
    expect(router.state.location.pathname).toBe('/disputes')
  })

  it('DISPATCHER: never polls disputes and shows no badge', async () => {
    items = [open(1)]
    signIn('DISPATCHER')
    renderLayout()
    expect(await screen.findByText('civic')).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 50))
    expect(disputeCalls()).toHaveLength(0)
    expect(screen.queryByTestId('nav-disputes-badge')).toBeNull()
  })
})

describe('a new dispute while Mona is on /disputes (R5 + R7)', () => {
  it('the badge poll brings the new card into the open list (the list itself does not poll)', async () => {
    let listItems: DisputeItem[] = []
    fetchMock.mockImplementation(async (input) => {
      const url = String(input)
      if (url === '/api/civic/disputes?status=OPEN&limit=20') return json({ items: listItems, next_cursor: null })
      if (url.startsWith('/api/civic/disputes')) return json({ items, next_cursor: null })
      return json([])
    })
    signIn('MANAGER')
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const router = createMemoryRouter(
      [{ element: <ConsoleLayout />, children: [{ path: '/disputes', element: <DisputesList /> }] }],
      { initialEntries: ['/disputes'] },
    )
    render(
      <QueryClientProvider client={client}>
        <CpToaster>
          <RouterProvider router={router} />
        </CpToaster>
      </QueryClientProvider>,
    )
    expect(await screen.findByText('No disputes here')).toBeInTheDocument()
    await waitFor(() => expect(disputeCalls()).toContain('/api/civic/disputes?status=OPEN&limit=100'))

    // Sara disputes: the next badge poll sees a new id.
    listItems = [dispute()]
    items = [{ id: DISPUTE_ID, ticket_id: dispute().ticket_id }]
    await act(async () => void (await client.refetchQueries({ queryKey: ['civic', 'disputes', { scope: 'badge' }] })))

    expect(await screen.findByTestId(`dispute-card-${DISPUTE_ID}`)).toBeInTheDocument()
    expect(screen.getByTestId('nav-disputes-badge')).toHaveTextContent('1')
    expect(useToastStore.getState().current?.title).toBe('New dispute on CP-7C3F4C6C')
  })
})

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(
    [
      {
        element: <ConsoleLayout />,
        children: ['/civic', '/admin', '/admin/zones', '/admin/departments', '/administrator', '/analytics'].map((p) => ({
          path: p,
          element: <p>{p}</p>,
        })),
      },
    ],
    { initialEntries: [path] },
  )
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

const navLink = (name: string) => screen.getByRole('link', { name })

describe('main nav active state (P6-02 extra item)', () => {
  it.each(['/admin', '/admin/zones', '/admin/departments'])('Admin is active on %s', async (path) => {
    signIn('MANAGER')
    renderAt(path)
    expect(await screen.findByText(path)).toBeInTheDocument()
    expect(navLink('Admin')).toHaveAttribute('aria-current', 'page')
  })

  it('Admin is not active on /administrator (whole path segments only)', async () => {
    signIn('MANAGER')
    renderAt('/administrator')
    expect(await screen.findByText('/administrator')).toBeInTheDocument()
    expect(navLink('Admin')).not.toHaveAttribute('aria-current')
  })

  it('other links keep the exact match', async () => {
    signIn('DISPATCHER')
    renderAt('/civic')
    expect(await screen.findByText('/civic')).toBeInTheDocument()
    expect(navLink('Civic map')).toHaveAttribute('aria-current', 'page')
    expect(navLink('Live SOS')).not.toHaveAttribute('aria-current')
  })
})

describe('language switch (P6-02 R7)', () => {
  afterEach(() => setLanguage('en'))

  it('switches the console to Arabic: <html dir="rtl" lang="ar">, Arabic labels, saved in cp.lang', async () => {
    signIn('MANAGER')
    renderAt('/admin/zones')
    const group = await screen.findByRole('group', { name: 'Language' })
    const ar = within(group).getByRole('button', { name: 'العربية' })
    expect(within(group).getByRole('button', { name: 'English' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(ar)
    expect(document.documentElement).toHaveAttribute('dir', 'rtl')
    expect(document.documentElement).toHaveAttribute('lang', 'ar')
    expect(window.localStorage.getItem('cp.lang')).toBe('ar')
    expect(within(screen.getByRole('group', { name: 'اللغة' })).getByRole('button', { name: 'العربية' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    await userEvent.click(screen.getByRole('button', { name: 'English' }))
    expect(document.documentElement).toHaveAttribute('dir', 'ltr')
    expect(window.localStorage.getItem('cp.lang')).toBe('en')
  })
})
