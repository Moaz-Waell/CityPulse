import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { http } from '@/shared/api/http'
import { REFRESH_TOKEN_KEY, type Role, useSession } from '@/shared/auth/session'

vi.mock('@/shared/map/worker', () => ({}))
// jsdom has no WebGL: the console pages render the map container with a stub.
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children: ReactNode }) => <div data-testid="maplibre">{children}</div>,
  AttributionControl: () => null,
  NavigationControl: () => null,
  Source: ({ children }: { children: ReactNode }) => <>{children}</>,
  Layer: () => null,
  Popup: () => null,
}))

const { routes } = await import('./router')
const { Providers } = await import('./providers')

const fetchMock = vi.fn<typeof fetch>()
const json = (body: unknown, status = 200, type = 'application/json') =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': type } })
const problem = (status: number, code: string) =>
  json({ type: `https://citypulse.local/problems/${code}`, title: code, status, code }, status, 'application/problem+json')

const NAMES: Record<Role, string> = {
  MANAGER: 'Mona Manager',
  DISPATCHER: 'Dina Dispatcher',
  CITIZEN: 'Sara Citizen',
  WORKER: 'Omar Roads Worker',
}

const loginResponse = (role: Role) =>
  json({
    access_token: 'access-1',
    refresh_token: 'refresh-1',
    expires_in: 900,
    user: { id: `id-${role}`, full_name: NAMES[role], role, kyc_status: 'VERIFIED' },
  })

beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <Providers>
      <RouterProvider router={router} />
    </Providers>,
  )
  return router
}

async function signInAs(role: Role) {
  fetchMock.mockResolvedValueOnce(loginResponse(role))
  const router = renderAt('/login')
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Phone number'), '01000000001')
  await user.type(screen.getByLabelText('Password'), 'CityPulse-dev-2026')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  return router
}

function signedIn(role: Role) {
  useSession.getState().setSession({
    accessToken: 'stale-access',
    refreshToken: 'refresh-1',
    user: { id: `id-${role}`, fullName: NAMES[role], role, kycStatus: 'VERIFIED' },
  })
}

describe('login redirects by role', () => {
  it('MANAGER lands on /civic with the manager nav, name and sign out', async () => {
    const router = await signInAs('MANAGER')
    await waitFor(() => expect(router.state.location.pathname).toBe('/civic'))
    const [, init] = fetchMock.mock.calls[0]!
    expect(fetchMock.mock.calls[0]![0]).toBe('/api/identity/auth/login')
    expect(init?.body).toBe('{"phone_number":"01000000001","password":"CityPulse-dev-2026"}')
    const nav = await screen.findByRole('navigation', { name: 'Console' })
    expect(within(nav).getByRole('link', { name: 'Triage' })).toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: 'Live SOS' })).not.toBeInTheDocument()
    expect(screen.getByTestId('console-user')).toHaveTextContent('Mona Manager')
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_KEY)).toBe('refresh-1')
    expect(useSession.getState().accessToken).toBe('access-1')
  })

  it('DISPATCHER lands on /dispatcher and sees Live SOS and the civic map (P3-04 R1)', async () => {
    const router = await signInAs('DISPATCHER')
    await waitFor(() => expect(router.state.location.pathname).toBe('/dispatcher'))
    const nav = await screen.findByRole('navigation', { name: 'Console' })
    expect(within(nav).getByRole('link', { name: 'Live SOS' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Civic map' })).toBeInTheDocument()
    expect(within(nav).queryByRole('link', { name: 'Triage' })).not.toBeInTheDocument()
  })

  it.each(['CITIZEN', 'WORKER'] as const)('%s is sent to /use-mobile-app', async (role) => {
    const router = await signInAs(role)
    await waitFor(() => expect(router.state.location.pathname).toBe('/use-mobile-app'))
    expect(await screen.findByRole('heading', { name: 'Use the CityPulse mobile app' })).toBeInTheDocument()
  })

  it('shows INVALID_CREDENTIALS in plain language and stays on /login', async () => {
    fetchMock.mockResolvedValueOnce(problem(401, 'INVALID_CREDENTIALS'))
    const router = renderAt('/login')
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Phone number'), '01000000001')
    await user.type(screen.getByLabelText('Password'), 'wrong-pass-1')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong phone number or password. Check both and try again.')
    expect(router.state.location.pathname).toBe('/login')
    expect(fetchMock).toHaveBeenCalledTimes(1) // no refresh attempt for a login 401
  })

  it('shows ACCOUNT_DISABLED in plain language', async () => {
    fetchMock.mockResolvedValueOnce(problem(403, 'ACCOUNT_DISABLED'))
    renderAt('/login')
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Phone number'), '01000000001')
    await user.type(screen.getByLabelText('Password'), 'CityPulse-dev-2026')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('This account is disabled.')
  })
})

describe('guards and session end', () => {
  it('a signed-out visit to /civic goes to /login', () => {
    const router = renderAt('/civic')
    expect(router.state.location.pathname).toBe('/login')
  })

  it('MANAGER opening /dispatcher is sent to their home page', () => {
    signedIn('MANAGER')
    const router = renderAt('/dispatcher')
    expect(router.state.location.pathname).toBe('/civic')
  })

  it('DISPATCHER may open /civic (P3-04 R1)', () => {
    signedIn('DISPATCHER')
    const router = renderAt('/civic')
    expect(router.state.location.pathname).toBe('/civic')
  })

  it.each(['MANAGER', 'DISPATCHER'] as const)('%s may open /dispatcher/history and sees it in the nav (P4-04 R8)', async (role) => {
    signedIn(role)
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ items: [], next_cursor: null }), { headers: { 'Content-Type': 'application/json' } }),
    )
    const router = renderAt('/dispatcher/history')
    expect(router.state.location.pathname).toBe('/dispatcher/history')
    const nav = await screen.findByRole('navigation', { name: 'Console' })
    expect(within(nav).getByRole('link', { name: 'SOS history' })).toHaveAttribute('aria-current', 'page')
    if (role === 'DISPATCHER') {
      expect(within(nav).getByRole('link', { name: 'Live SOS' })).not.toHaveAttribute('aria-current')
    }
    expect(await screen.findByRole('heading', { name: 'SOS history' })).toBeInTheDocument()
  })

  it('DISPATCHER opening a manager page is sent to /dispatcher', () => {
    signedIn('DISPATCHER')
    const router = renderAt('/analytics')
    expect(router.state.location.pathname).toBe('/dispatcher')
  })

  it('a failed refresh after a 401 ends on /login', async () => {
    signedIn('MANAGER')
    const router = renderAt('/civic')
    expect(router.state.location.pathname).toBe('/civic')
    fetchMock.mockResolvedValueOnce(problem(401, 'TOKEN_EXPIRED')).mockResolvedValueOnce(problem(401, 'TOKEN_REVOKED'))
    await act(async () => {
      await http('/civic/tickets').catch(() => undefined)
    })
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(await screen.findByRole('heading', { name: 'Sign in to the console' })).toBeInTheDocument()
  })

  it('sign out calls /auth/logout and returns to /login', async () => {
    signedIn('DISPATCHER')
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }))
    const router = renderAt('/dispatcher')
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Sign out' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(fetchMock.mock.calls[0]![0]).toBe('/api/identity/auth/logout')
  })

  it('a reloaded tab restores the session from sessionStorage and stays on the page', async () => {
    window.sessionStorage.setItem(REFRESH_TOKEN_KEY, 'refresh-1')
    useSession.setState({ status: 'restoring', accessToken: null, user: null })
    fetchMock
      .mockResolvedValueOnce(json({ access_token: 'access-2', refresh_token: 'refresh-2' }))
      .mockResolvedValueOnce(json({ id: 'id-M', full_name: 'Mona Manager', role: 'MANAGER', kyc_status: 'VERIFIED', address: null }))
    const router = renderAt('/triage')
    await waitFor(() => expect(screen.getByTestId('console-user')).toHaveTextContent('Mona Manager'))
    expect(router.state.location.pathname).toBe('/triage')
  })
})

describe('admin routes (P6-03)', () => {
  it('MANAGER: /admin redirects to /admin/departments inside the admin layout', async () => {
    signedIn('MANAGER')
    fetchMock.mockImplementation(async (input) =>
      String(input) === '/api/civic/departments'
        ? json([{ id: 1, code: 'ROADS', name: 'Roads', is_active: true, created_at: '2026-12-01T08:00:00Z' }])
        : json([]),
    )
    const router = renderAt('/admin')
    await waitFor(() => expect(router.state.location.pathname).toBe('/admin/departments'))
    expect(screen.getByRole('heading', { level: 1, name: 'Administration' })).toBeInTheDocument()
    const sub = screen.getByRole('navigation', { name: 'Administration sections' })
    expect(within(sub).getByRole('link', { name: 'Departments' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('cell', { name: 'Roads' })).toBeInTheDocument()
  })

  it.each(['/admin', '/admin/zones'])('DISPATCHER opening %s gets the same guard: sent to /dispatcher', (path) => {
    signedIn('DISPATCHER')
    const router = renderAt(path)
    expect(router.state.location.pathname).toBe('/dispatcher')
  })

  it.each(['/admin', '/admin/zones'])('signed out, %s goes to /login', (path) => {
    const router = renderAt(path)
    expect(router.state.location.pathname).toBe('/login')
  })
})

describe('crews, staff and set-password routes (P6-06)', () => {
  it.each([
    ['/admin/crews', 'Crews'],
    ['/admin/staff', 'Staff'],
  ])('MANAGER opens %s inside the admin layout with its sub-navigation tab marked', async (path, tab) => {
    signedIn('MANAGER')
    fetchMock.mockImplementation(async (input) =>
      String(input).startsWith('/api/identity/staff') ? json({ items: [], next_cursor: null }) : json([]),
    )
    const router = renderAt(path)
    expect(router.state.location.pathname).toBe(path)
    const sub = screen.getByRole('navigation', { name: 'Administration sections' })
    expect(within(sub).getByRole('link', { name: tab })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('heading', { level: 2, name: tab === 'Crews' ? 'Crews' : 'Staff accounts' })).toBeInTheDocument()
  })

  it.each(['DISPATCHER', 'WORKER', 'CITIZEN'] as const)('%s opening /admin/crews is turned away', (role) => {
    signedIn(role)
    const router = renderAt('/admin/crews')
    expect(router.state.location.pathname).not.toBe('/admin/crews')
  })

  it('signed out, /admin/staff goes to /login', () => {
    const router = renderAt('/admin/staff')
    expect(router.state.location.pathname).toBe('/login')
  })

  it('/set-password is reachable signed out and the login page links to it', async () => {
    const router = renderAt('/login')
    const user = userEvent.setup()
    await user.click(screen.getByRole('link', { name: 'Set or forgot your password?' }))
    expect(router.state.location.pathname).toBe('/set-password')
    expect(screen.getByRole('heading', { level: 1, name: 'Set or reset your password' })).toBeInTheDocument()
    expect(screen.getByLabelText('Phone number')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /English|العربية/ })).not.toBeInTheDocument()
  })
})
