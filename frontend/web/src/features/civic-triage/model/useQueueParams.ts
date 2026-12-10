import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import { PARAM, parseQueueFilters, type QueueFilters, writeQueueFilters } from './queue'

/** URL-backed queue state: `tab`, `category`, `zone` and the open `ticket` (replace, not push). */
export function useQueueParams() {
  const [params, setParams] = useSearchParams()
  const filters = useMemo(() => parseQueueFilters(params), [params])
  const selectedId = params.get(PARAM.ticket)

  const setFilters = useCallback(
    (next: Partial<QueueFilters>) =>
      setParams((p) => writeQueueFilters(p, { ...parseQueueFilters(p), ...next }), { replace: true }),
    [setParams],
  )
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

  return { filters, selectedId, setFilters, select }
}
