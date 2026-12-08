import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { useSession } from '@/shared/auth/session'
import { CpToaster } from '@/shared/design-system'
import { ConsoleSocket, type ConnectionState } from '@/shared/realtime/consoleSocket'
import type { Tone } from '../model/sound'
import { DINA } from './fixtures'

/** A WebSocket stand-in the test drives by hand (no network). */
export class FakeSocket {
  static OPEN = 1
  static instances: FakeSocket[] = []
  readyState = 0
  sent: string[] = []
  onopen: (() => void) | null = null
  onmessage: ((e: { data: unknown }) => void) | null = null
  onclose: ((e: { code: number }) => void) | null = null
  onerror: (() => void) | null = null
  constructor(public url: string) {
    FakeSocket.instances.push(this)
  }
  send(data: string) {
    this.sent.push(data)
  }
  close(code = 1000) {
    this.readyState = 3
    this.onclose?.({ code })
  }
  serverOpen() {
    this.readyState = 1
    this.onopen?.()
  }
  serverSend(frame: unknown) {
    this.onmessage?.({ data: JSON.stringify(frame) })
  }
  frames() {
    return this.sent.map((s) => JSON.parse(s) as { type: string })
  }
}

export const fakeSocketFactory = (onState: (s: ConnectionState) => void) =>
  new ConsoleSocket({
    url: 'ws://test/ws/emergency/console',
    getToken: () => 'jwt-test',
    WebSocketImpl: FakeSocket as unknown as new (url: string) => WebSocket,
    random: () => 1,
    onStateChange: onState,
  })

export function fakeTone(): Tone & { plays: number } {
  const tone = {
    unlocked: false,
    plays: 0,
    async unlock() {
      tone.unlocked = true
      return true
    },
    play(muted: boolean) {
      if (muted || !tone.unlocked) return false
      tone.plays += 1
      return true
    },
  }
  return tone
}

export function signInDispatcher(id = DINA) {
  useSession.getState().setSession({
    accessToken: 'jwt-test',
    refreshToken: 'ref-test',
    user: { id, fullName: 'Test Dispatcher', role: 'DISPATCHER', kycStatus: 'VERIFIED' },
  })
}

export function renderWithProviders(ui: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <CpToaster>{ui}</CpToaster>
      </QueryClientProvider>,
    ),
  }
}
