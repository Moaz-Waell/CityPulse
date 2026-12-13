import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { expect, vi } from 'vitest'
import { useSession } from '@/shared/auth/session'
import { CpToaster, useToastStore } from '@/shared/design-system'

export const json = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: {
      'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json',
      ...headers,
    },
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
    user: {
      id: 'mona',
      fullName: 'Mona Manager',
      role: 'MANAGER',
      kycStatus: 'VERIFIED',
    },
  })
}

export function resetAll() {
  vi.unstubAllGlobals()
  useSession.getState().clear()
  useToastStore.getState().dismiss()
}

export const lastToast = () => useToastStore.getState().current

export function renderWithClient(ui: ReactNode) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const view = render(
    <QueryClientProvider client={client}>
      <CpToaster>{ui}</CpToaster>
    </QueryClientProvider>,
  )
  return { ...view, client }
}

/** Every toast title / description shown so far (the store keeps only the current one). */
export function recordToasts() {
  const seen: string[] = []
  const unsubscribe = useToastStore.subscribe((s) => {
    if (s.current) seen.push([s.current.title, s.current.description].filter(Boolean).join(' '))
  })
  return { seen, unsubscribe }
}

/**
 * R4: no phone number in a query key, a mutation key, a fetch URL, a toast or a console line.
 * `phones` = the exact fixture numbers; the regex catches any Egyptian mobile number too.
 */
export function expectNoPhoneLeak(
  client: QueryClient,
  fetchMock: ReturnType<typeof mockFetch>,
  toasts: readonly string[],
  consoleLines: readonly string[],
  phones: readonly string[],
) {
  const places: Record<string, string[]> = {
    queryKeys: client
      .getQueryCache()
      .getAll()
      .map((q) => JSON.stringify(q.queryKey)),
    mutationKeys: client
      .getMutationCache()
      .getAll()
      .map((m) => JSON.stringify(m.options.mutationKey ?? null)),
    urls: fetchMock.mock.calls.map(([u]) => String(u)),
    toasts: [...toasts],
    console: [...consoleLines],
  }
  const variants = phones.flatMap((p) => [p, p.replace('+20', '0'), encodeURIComponent(p)])
  for (const [place, values] of Object.entries(places)) {
    for (const v of values) {
      for (const p of variants) expect(v.includes(p), `${place} holds a phone number: ${v}`).toBe(false)
      expect(v, place).not.toMatch(/(\+20|\b0)1\d{9}/)
    }
  }
}

/** Spies on every console method; returns the printed lines. */
export function spyConsole() {
  const lines: string[] = []
  const methods = ['log', 'info', 'warn', 'error', 'debug'] as const
  const spies = methods.map((m) =>
    vi.spyOn(console, m).mockImplementation((...args: unknown[]) => {
      lines.push(args.map((a) => (typeof a === 'string' ? a : (JSON.stringify(a) ?? String(a)))).join(' '))
    }),
  )
  return { lines, restore: () => spies.forEach((s) => s.mockRestore()) }
}
