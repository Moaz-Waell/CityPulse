import { useCallback, useEffect, useRef, useState } from 'react'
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

/**
 * Countdown for the §18 wait rule in a dialog: `start(error)` after a `503` begins "wait N s"
 * (attempt 0, 1, 2 … across consecutive 503s); `reset()` after a success. `seconds` is 0 when the
 * submit button may be pressed again.
 */
export function useRetryCountdown() {
  const [seconds, setSeconds] = useState(0)
  const attempt = useRef(0)

  const waiting = seconds > 0
  useEffect(() => {
    if (!waiting) return
    const id = setInterval(() => setSeconds((s) => Math.max(0, s - 1)), 1000)
    return () => clearInterval(id)
  }, [waiting])

  const start = useCallback((error: unknown) => {
    setSeconds(retryWaitSeconds(error, attempt.current))
    attempt.current += 1
  }, [])
  const reset = useCallback(() => {
    attempt.current = 0
    setSeconds(0)
  }, [])

  return { seconds, start, reset }
}
