import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children }: { children: ReactNode }) => <div data-testid="maplibre">{children}</div>,
  AttributionControl: () => null,
  NavigationControl: () => null,
  Source: ({ children }: { children: ReactNode }) => <>{children}</>,
  Layer: () => null,
}))

const { DepartmentsPage } = await import('./DepartmentsPage')

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async () => new Response('[]', { headers: { 'Content-Type': 'application/json' } })),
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

describe('DepartmentsPage', () => {
  it('composes the departments screen: heading, "New" action and the empty state', async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <DepartmentsPage />
      </QueryClientProvider>,
    )
    expect(screen.getByRole('heading', { level: 2, name: 'Departments' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^New / })).toBeInTheDocument()
    expect(await screen.findByText('No departments yet')).toBeInTheDocument()
  })
})
