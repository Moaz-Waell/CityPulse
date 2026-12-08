/**
 * New-alert sound (R6): one short tone per new RECEIVED alert, generated with Web Audio (no audio
 * file, so no third-party asset or licence). Browsers block audio until a user gesture, so the
 * page shows "Click to enable sound" until `unlock()` ran inside a click/key handler.
 */
export const SOUND_MUTED_KEY = 'citypulse.dispatcher.soundMuted'

export function readMuted(): boolean {
  try {
    return window.localStorage.getItem(SOUND_MUTED_KEY) === '1'
  } catch {
    return false
  }
}

export function writeMuted(muted: boolean): void {
  try {
    window.localStorage.setItem(SOUND_MUTED_KEY, muted ? '1' : '0')
  } catch {
    // Storage blocked (private mode, policy): keep the in-memory value only.
  }
}

/**
 * Decides when to ring. Alerts in the first `GET /active` snapshot were already waiting when the
 * console opened (they pulse, but do not ring); every later RECEIVED alert rings once.
 */
export class NewAlertNotifier {
  private readonly rung = new Set<string>()
  private seeded = false

  get isSeeded(): boolean {
    return this.seeded
  }

  seed(ids: Iterable<string>): void {
    for (const id of ids) this.rung.add(id)
    this.seeded = true
  }

  shouldRing(id: string, status: string): boolean {
    if (status !== 'RECEIVED' || this.rung.has(id)) return false
    this.rung.add(id)
    return true
  }
}

export interface Tone {
  readonly unlocked: boolean
  /** Call from a user gesture. Resolves true once audio may play. */
  unlock: () => Promise<boolean>
  /** Plays the tone; false when muted, locked or unsupported. */
  play: (muted: boolean) => boolean
}

const defaultContext = () => new AudioContext()

/** Two 120 ms beeps at 880 Hz (~0.4 s in total). */
export function createTone(makeContext: () => AudioContext = defaultContext): Tone {
  let ctx: AudioContext | null = null
  let unlocked = false
  return {
    get unlocked() {
      return unlocked
    },
    async unlock() {
      try {
        ctx ??= makeContext()
        if (ctx.state === 'suspended') await ctx.resume()
        unlocked = ctx.state === 'running'
      } catch {
        unlocked = false
      }
      return unlocked
    },
    play(muted) {
      if (muted || !unlocked || !ctx) return false
      const t0 = ctx.currentTime
      for (const offset of [0, 0.2]) {
        const osc = ctx.createOscillator()
        const gain = ctx.createGain()
        osc.type = 'sine'
        osc.frequency.setValueAtTime(880, t0 + offset)
        gain.gain.setValueAtTime(0.25, t0 + offset)
        gain.gain.exponentialRampToValueAtTime(0.001, t0 + offset + 0.12)
        osc.connect(gain)
        gain.connect(ctx.destination)
        osc.start(t0 + offset)
        osc.stop(t0 + offset + 0.12)
      }
      return true
    },
  }
}
