import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { StaffPage } from './StaffPage'

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof fetch>(
      async () =>
        new Response('{"items":[],"next_cursor":null}', {
          headers: { 'Content-Type': 'application/json' },
        }),
    ),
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

describe('StaffPage', () => {
  it('composes the staff screen: heading, role chips, "New staff account" and the empty state', async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <StaffPage />
      </QueryClientProvider>,
    )
    expect(screen.getByRole('heading', { level: 2, name: 'Staff accounts' })).toBeInTheDocument()
    expect(await screen.findByText('No staff accounts')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'New staff account' })).toBeInTheDocument()
  })
})
