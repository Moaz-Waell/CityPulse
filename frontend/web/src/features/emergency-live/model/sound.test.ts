import { describe, expect, it, vi } from 'vitest'
import { A1, A2 } from '../test/fixtures'
import { createTone, NewAlertNotifier, readMuted, SOUND_MUTED_KEY, writeMuted } from './sound'

describe('new-alert sound (R6)', () => {
  it('rings once per new RECEIVED alert — not per frame, not for the first snapshot', () => {
    const n = new NewAlertNotifier()
    expect(n.isSeeded).toBe(false)
    n.seed([A1])
    expect(n.shouldRing(A1, 'RECEIVED')).toBe(false)
    expect(n.shouldRing(A2, 'RECEIVED')).toBe(true)
    expect(n.shouldRing(A2, 'RECEIVED')).toBe(false)
    expect(n.shouldRing('x', 'ACKNOWLEDGED')).toBe(false)
  })

  it('frames before the first snapshot still ring (the alert is new to this console)', () => {
    const n = new NewAlertNotifier()
    expect(n.shouldRing(A1, 'RECEIVED')).toBe(true)
    n.seed([A1, A2])
    expect(n.shouldRing(A2, 'RECEIVED')).toBe(false)
  })

  it('mute is stored in localStorage and survives a broken storage', () => {
    expect(readMuted()).toBe(false)
    writeMuted(true)
    expect(window.localStorage.getItem(SOUND_MUTED_KEY)).toBe('1')
    expect(readMuted()).toBe(true)
    const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(readMuted()).toBe(false)
    expect(() => writeMuted(true)).not.toThrow()
    get.mockRestore()
    set.mockRestore()
  })

  it('the Web Audio tone plays only after unlock and never while muted', async () => {
    const start = vi.fn()
    const ctx = {
      state: 'suspended' as AudioContextState,
      currentTime: 0,
      destination: {},
      resume: vi.fn(async function (this: { state: AudioContextState }) {
        ctx.state = 'running'
      }),
      createOscillator: () => ({ type: '', frequency: { setValueAtTime: vi.fn() }, connect: vi.fn(), start, stop: vi.fn() }),
      createGain: () => ({ gain: { setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() }, connect: vi.fn() }),
    }
    const tone = createTone(() => ctx as unknown as AudioContext)
    expect(tone.play(false)).toBe(false)
    expect(start).not.toHaveBeenCalled()
    expect(await tone.unlock()).toBe(true)
    expect(tone.play(true)).toBe(false)
    expect(tone.play(false)).toBe(true)
    expect(start).toHaveBeenCalledTimes(2) // two short beeps, one tone
  })

  it('no Web Audio in the browser → unlock reports false, play is a no-op', async () => {
    const tone = createTone(() => {
      throw new Error('no AudioContext')
    })
    expect(await tone.unlock()).toBe(false)
    expect(tone.play(false)).toBe(false)
  })
})
