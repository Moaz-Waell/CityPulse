import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { CrewsPage } from './CrewsPage'

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(async () => new Response('[]', { headers: { 'Content-Type': 'application/json' } })),
  )
  useSession.getState().setSession({
    accessToken: 'a',
    refreshToken: 'r',
    user: {
      id: 'mona',
      fullName: 'Mona',
      role: 'MANAGER',
      kycStatus: 'VERIFIED',
    },
  })
})
afterEach(() => {
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

describe('CrewsPage', () => {
  it('composes the crews screen: heading, "New crew" and the empty state', async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <CrewsPage />
      </QueryClientProvider>,
    )
    expect(screen.getByRole('heading', { level: 2, name: 'Crews' })).toBeInTheDocument()
    expect(await screen.findByText('No crews yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'New crew' })).toBeInTheDocument()
  })
})
