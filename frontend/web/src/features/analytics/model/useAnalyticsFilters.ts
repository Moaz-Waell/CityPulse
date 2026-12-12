import { useCallback, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { type AnalyticsFilters, parseFilters, windowFor, writeFilters } from './filters'

/**
 * URL-backed analytics filters (R1). Every change replaces the history entry (no back-button
 * spam). The window is anchored at page load and moved to "now" on every filter change.
 */
export function useAnalyticsFilters() {
  const [params, setParams] = useSearchParams()
  const filters = useMemo(() => parseFilters(params), [params])
  const [nowMs, setNowMs] = useState(() => Date.now())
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
