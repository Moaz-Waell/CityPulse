import { useCallback, useEffect, useState } from 'react'

/** "Wait N s" countdown for the §18 wait rule; `remaining` is 0 when not waiting. */
export function useCountdown(): { remaining: number; start: (seconds: number) => void } {
  const [until, setUntil] = useState<number | null>(null)
  const [remaining, setRemaining] = useState(0)

  useEffect(() => {
    if (until === null) return
    const tick = () => {
      const left = Math.max(0, Math.ceil((until - Date.now()) / 1000))
      setRemaining(left)
      if (left === 0) setUntil(null)
    }
    tick()
    const id = setInterval(tick, 250)
    return () => clearInterval(id)
  }, [until])

  const start = useCallback((seconds: number) => {
    if (seconds > 0) setUntil(Date.now() + seconds * 1000)
  }, [])

  return { remaining, start }
}
