import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import {
  type CivicFilters,
  clearFilters,
  type MapView,
  PARAM,
  parseFilters,
  parseView,
  writeFilters,
  writeView,
} from './filters'

/**
 * URL-backed console state (R3, R6): filters, the selected ticket (`ticket=`) and the map view.
 * Every write replaces the history entry so the back button leaves the page instead of
 * stepping through filter clicks.
 */
export function useCivicFilters() {
  const [params, setParams] = useSearchParams()
  const filters = useMemo(() => parseFilters(params), [params])
  // The initial view is read once: later moves write the URL but must not re-centre the map.
  const initialView = useMemo(() => parseView(params), []) // eslint-disable-line react-hooks/exhaustive-deps
  const selectedId = params.get(PARAM.ticket)

  const setFilters = useCallback(
    (next: Partial<CivicFilters>) => setParams((p) => writeFilters(p, { ...parseFilters(p), ...next }), { replace: true }),
    [setParams],
  )
  const clear = useCallback(() => setParams((p) => clearFilters(p), { replace: true }), [setParams])
  const setView = useCallback((view: MapView) => setParams((p) => writeView(p, view), { replace: true }), [setParams])
  const select = useCallback(
    (id: string | null) =>
      setParams(
        (p) => {
          const next = new URLSearchParams(p)
          if (id) next.set(PARAM.ticket, id)
          else next.delete(PARAM.ticket)
          return next
        },
        { replace: true },
      ),
    [setParams],
  )

  return { filters, initialView, selectedId, setFilters, clear, setView, select }
}
