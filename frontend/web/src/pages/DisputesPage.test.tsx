import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { DisputesPage } from './DisputesPage'

const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
const fetchMock = vi.fn<typeof fetch>(async (input) => {
  const url = String(input)
  if (url.startsWith('/api/civic/disputes?')) return json({ items: [], next_cursor: null })
  return json([])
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

describe('DisputesPage', () => {
  it('renders the title, the status chips and the empty state', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const router = createMemoryRouter([{ path: '/disputes', element: <DisputesPage /> }], { initialEntries: ['/disputes'] })
    render(
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    )
    expect(screen.getByRole('heading', { level: 1, name: 'Disputes' })).toBeInTheDocument()
    expect(screen.getByTestId('disputes-filter-OPEN')).toHaveAttribute('aria-pressed', 'true')
    expect(await screen.findByText('No disputes here')).toBeInTheDocument()
  })
})
