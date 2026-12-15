import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { LoginForm } from './LoginForm'

const signedIn = {
  access_token: 'access',
  refresh_token: 'refresh',
  token_type: 'Bearer',
  expires_in: 900,
  user: { id: 'dina', full_name: 'Dina Dispatcher', role: 'DISPATCHER', kyc_status: 'VERIFIED' },
}

async function signInWith(phone: string, password: string) {
  const fetchMock = vi.fn<typeof fetch>(
    async () => new Response(JSON.stringify(signedIn), { status: 200, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  const onSignedIn = vi.fn()
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <MemoryRouter>
        <LoginForm onSignedIn={onSignedIn} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Phone number'), phone)
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  await waitFor(() => expect(onSignedIn).toHaveBeenCalledOnce())
  return JSON.parse(String(fetchMock.mock.calls[0]![1]?.body)) as unknown
}

afterEach(() => {
  vi.unstubAllGlobals()
  useSession.getState().clear()
})

describe('LoginForm digits (P7-04 R9)', () => {
  it.each([
    ['Arabic-Indic', ' ٠١٠٠٠٠٠٠١٩٩ '],
    ['Persian', '۰۱۰۰۰۰۰۰۱۹۹'],
    ['mixed', '٠١٠۰۰۰00۱٩9'],
  ])('sends a phone typed in %s digits as ASCII', async (_name, phone) => {
    expect(await signInWith(phone, 'pass-2026')).toEqual({ phone_number: '01000000199', password: 'pass-2026' })
  })

  it('never changes the password', async () => {
    expect(await signInWith('01000000199', ' سر٢٠٢٦ ')).toEqual({ phone_number: '01000000199', password: ' سر٢٠٢٦ ' })
  })
})
