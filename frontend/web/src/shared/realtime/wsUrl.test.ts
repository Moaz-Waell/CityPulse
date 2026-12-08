import { describe, expect, it } from 'vitest'
import { wsUrl } from './wsUrl'

describe('wsUrl', () => {
  it('uses VITE_WS_BASE when set, else the page host with ws/wss', () => {
    expect(wsUrl('/ws/emergency/console', 'ws://localhost:8080/')).toBe('ws://localhost:8080/ws/emergency/console')
    expect(wsUrl('/ws/x', '', { protocol: 'http:', host: 'localhost:5173' } as Location)).toBe('ws://localhost:5173/ws/x')
    expect(wsUrl('ws/x', undefined, { protocol: 'https:', host: 'demo.example' } as Location)).toBe('wss://demo.example/ws/x')
  })
})
