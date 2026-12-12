import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { CpToaster, useToastStore } from '@/shared/design-system'

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json', ...headers },
  })

export type Route = (url: string, init: RequestInit | undefined) => Response | Promise<Response> | undefined

/** A fetch mock answering by `METHOD url` handlers; unknown requests fail the test loudly. */
export function mockFetch(handler: Route) {
  const fetchMock = vi.fn<typeof fetch>(async (input, init) => {
    const res = await handler(String(input), init)
    if (!res) throw new Error(`unexpected ${init?.method ?? 'GET'} ${String(input)}`)
    return res
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export const calls = (fetchMock: ReturnType<typeof mockFetch>, method: string, url: string) =>
  fetchMock.mock.calls.filter(([u, i]) => String(u) === url && (i?.method ?? 'GET') === method)

export const bodyOf = (call: Parameters<typeof fetch>) => JSON.parse(String(call[1]?.body)) as unknown

export function signInManager() {
  useSession.getState().setSession({
    accessToken: 'a',
    refreshToken: 'r',
    user: { id: 'mona', fullName: 'Mona Manager', role: 'MANAGER', kycStatus: 'VERIFIED' },
  })
}

export function resetAll() {
  vi.unstubAllGlobals()
  useSession.getState().clear()
  useToastStore.getState().dismiss()
}

export const lastToast = () => useToastStore.getState().current

export function renderWithClient(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <CpToaster>{ui}</CpToaster>
    </QueryClientProvider>,
  )
}
