import { isProblemError } from '@/shared/api/problem'
import type { AlertView, LifecycleAction } from '../api/emergencyApi'

/**
 * Which lifecycle buttons the drawer shows, and what a problem means (R5, architecture §19.5).
 * The server stays authoritative: a stale view can still get `409`/`403`, which reloads the alert.
 */
export interface ActionButton {
  action: LifecycleAction
  enabled: boolean
  /** i18n key of the tooltip on a disabled button. */
  reasonKey?: string
}

/** Actions per status; `handlerOnly` = only `handled_by` may press them. */
const BY_STATUS: Partial<Record<AlertView['status'], { action: LifecycleAction; handlerOnly: boolean }[]>> = {
  RECEIVED: [
    { action: 'acknowledge', handlerOnly: false },
    { action: 'false-alarm', handlerOnly: false },
  ],
  ACKNOWLEDGED: [
    { action: 'dispatch', handlerOnly: true },
    { action: 'false-alarm', handlerOnly: true },
  ],
  DISPATCHED: [{ action: 'on-scene', handlerOnly: true }],
  ON_SCENE: [{ action: 'close', handlerOnly: true }],
}

export function actionsFor(view: AlertView, userId: string | null): ActionButton[] {
  return (BY_STATUS[view.status] ?? []).map(({ action, handlerOnly }) => {
    const enabled = !handlerOnly || (userId !== null && view.handled_by === userId)
    return enabled ? { action, enabled } : { action, enabled, reasonKey: 'dispatcher.actions.notHandlerHint' }
  })
}

/** The console has no staff-name lookup: "You" or "another dispatcher". */
export function handlerOf(view: AlertView, userId: string | null): 'you' | 'other' | null {
  if (!view.handled_by) return null
  return view.handled_by === userId ? 'you' : 'other'
}

export const MAX_WAIT_S = 30

/** §18 wait rule: `max(back-off step, Retry-After)`, capped at 30 s. Steps 1, 2, 4, 8 … s. */
export function retryWaitSeconds(error: unknown, attempt: number): number {
  const step = Math.min(MAX_WAIT_S, 2 ** Math.max(0, attempt))
  const retryAfter = isProblemError(error) ? (error.retryAfterS ?? 0) : 0
  return Math.min(MAX_WAIT_S, Math.max(step, retryAfter))
}

export interface ProblemMeaning {
  /** i18n key, or null when `text` (the server's plain-language detail) should be shown. */
  key: string | null
  params?: Record<string, string>
  text?: string
  /** Reload the alert (state moved under us). */
  reload: boolean
  /** Seconds to keep the button disabled ("wait N s"); 0 = no wait. */
  waitS: number
}

const KNOWN = new Set([
  'ALREADY_HANDLED_BY_OTHER',
  'EMERGENCY_INVALID_TRANSITION',
  'NOT_HANDLER',
  'EMERGENCY_NOT_FOUND',
  'ALERT_FINAL',
  'CALL_IN_PROGRESS',
  'VALIDATION_FAILED',
  'AUTH_ROLE_FORBIDDEN',
])
const RELOAD = new Set(['ALREADY_HANDLED_BY_OTHER', 'EMERGENCY_INVALID_TRANSITION', 'NOT_HANDLER', 'ALERT_FINAL', 'CALL_IN_PROGRESS'])

export function describeProblem(error: unknown, attempt = 0): ProblemMeaning {
  if (!isProblemError(error)) return { key: 'dispatcher.problem.generic', reload: false, waitS: 0 }
  if (error.status === 503) {
    return { key: 'dispatcher.problem.unavailable', reload: false, waitS: retryWaitSeconds(error, attempt) }
  }
  if (error.status === 0) return { key: 'dispatcher.problem.network', reload: false, waitS: 0 }
  const code = error.code ?? ''
  if (KNOWN.has(code)) {
    const current = error.extras.current_status
    return {
      key: `dispatcher.problem.${code}`,
      params: typeof current === 'string' ? { status: current } : undefined,
      reload: RELOAD.has(code),
      waitS: 0,
    }
  }
  return { key: null, text: error.detail ?? error.title, reload: error.status === 409, waitS: 0 }
}
