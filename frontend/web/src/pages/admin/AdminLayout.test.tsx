import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { ADMIN_NAV } from './adminNav'

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children: ReactNode }) => <div data-testid="maplibre">{children}</div>,
  AttributionControl: () => null,
  NavigationControl: () => null,
  Source: ({ children }: { children: ReactNode }) => <>{children}</>,
  Layer: () => null,
}))

const { AdminLayout } = await import('./AdminLayout')
const { adminChildren } = await import('./adminRoutes')

const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async () => json([])),
  )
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

function renderAt(path: string) {
  const router = createMemoryRouter([{ path: '/admin', element: <AdminLayout />, children: adminChildren }], {
    initialEntries: [path],
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return router
}

describe('AdminLayout (R1)', () => {
  it('ADMIN_NAV lists departments, categories, zones, crews, staff (paths match the child routes)', () => {
    expect(ADMIN_NAV.map((n) => n.path)).toEqual(['departments', 'categories', 'zones', 'crews', 'staff'])
    const childPaths = adminChildren.map((r) => r.path).filter(Boolean)
    for (const item of ADMIN_NAV) expect(childPaths).toContain(item.path)
  })

  it('/admin → /admin/departments; header + sub-navigation with the current tab marked', async () => {
    const router = renderAt('/admin')
    expect(router.state.location.pathname).toBe('/admin/departments')
    expect(screen.getByRole('heading', { level: 1, name: 'Administration' })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Administration sections' })
    expect(within(nav).getAllByRole('link').map((l) => l.textContent)).toEqual(['Departments', 'Categories', 'Zones', 'Crews', 'Staff'])
    expect(within(nav).getByRole('link', { name: 'Departments' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('heading', { level: 2, name: 'Departments' })).toBeInTheDocument()
  })

  it('the sub-navigation is keyboard reachable and switches pages', async () => {
    const user = userEvent.setup()
    const router = renderAt('/admin/departments')
    await user.tab()
    expect(screen.getByRole('link', { name: 'Departments' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('link', { name: 'Categories' })).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(router.state.location.pathname).toBe('/admin/categories')
    expect(screen.getByRole('link', { name: 'Categories' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('link', { name: 'Departments' })).not.toHaveAttribute('aria-current')
  })

  it('renders right-to-left with logical spacing only', () => {
    document.documentElement.dir = 'rtl'
    try {
      renderAt('/admin/zones')
      const nav = screen.getByRole('navigation', { name: 'Administration sections' })
      expect(nav.closest('[dir="rtl"]') ?? document.documentElement).toHaveAttribute('dir', 'rtl')
      const classes = [nav, ...nav.querySelectorAll('*')].map((el) => el.getAttribute('class') ?? '').join(' ')
      expect(classes).not.toMatch(/\b(ml|mr|pl|pr|left|right)-/)
    } finally {
      document.documentElement.dir = 'ltr'
    }
  })
})
