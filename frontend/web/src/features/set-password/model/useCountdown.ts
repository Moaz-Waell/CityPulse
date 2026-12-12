import { useCallback, useEffect, useState } from 'react'

/** Whole-second countdown ("Resend code in N s"); `start(n)` restarts it, 0 = done. */
export function useCountdown() {
  const [seconds, setSeconds] = useState(0)
  const running = seconds > 0
  useEffect(() => {
    if (!running) return
    const id = setInterval(() => setSeconds((s) => Math.max(0, s - 1)), 1000)
    return () => clearInterval(id)
  }, [running])
  const start = useCallback((n: number) => setSeconds(Math.max(0, Math.ceil(n))), [])
  return { seconds, start }
}
