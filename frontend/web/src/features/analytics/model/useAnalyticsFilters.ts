import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { ANALYTICS_REFRESH_MS, type AnalyticsFilters, parseFilters, windowFor, writeFilters } from './filters'

/**
 * URL-backed analytics filters (R1). Every change replaces the history entry (no back-button
 * spam). The window ends at "now" (rounded down to the minute): set at page load, on every filter
 * change and every 5 min while the page stays open, so new figures appear without a reload.
 */
export function useAnalyticsFilters() {
  const [params, setParams] = useSearchParams()
  const filters = useMemo(() => parseFilters(params), [params])
  const [nowMs, setNowMs] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), ANALYTICS_REFRESH_MS)
    return () => clearInterval(id)
  }, [])
  const window = useMemo(() => windowFor(filters.period, nowMs), [filters.period, nowMs])

  const setFilters = useCallback(
    (next: Partial<AnalyticsFilters>) => {
      setNowMs(Date.now())
      setParams((p) => writeFilters(p, { ...parseFilters(p), ...next }), { replace: true })
    },
    [setParams],
  )

  return { filters, window, setFilters }
}
