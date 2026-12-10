import { isProblemError } from './problem'

/** Every console wait is capped at 30 s (CLAUDE.md §13, architecture §18). */
export const MAX_RETRY_WAIT_S = 30

/**
 * §18 wait rule for a `503`: wait `max(back-off step, Retry-After)`, capped at 30 s.
 * Back-off steps 1, 2, 4, 8 … s for attempt 0, 1, 2, 3 …; the retry button stays disabled while
 * "wait N s" is shown.
 */
export function retryWaitSeconds(error: unknown, attempt: number): number {
  const step = Math.min(MAX_RETRY_WAIT_S, 2 ** Math.max(0, attempt))
  const retryAfter = isProblemError(error) ? (error.retryAfterS ?? 0) : 0
  return Math.min(MAX_RETRY_WAIT_S, Math.max(step, retryAfter))
}
