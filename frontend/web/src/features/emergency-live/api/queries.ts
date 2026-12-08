import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import {
  type AlertView,
  getAlert,
  getHistory,
  type HistoryQuery,
  type LifecycleAction,
  type LifecycleBody,
  postLifecycle,
} from './emergencyApi'

export const HISTORY_PAGE_LIMIT = 20

/** GET /{id}. `audio_url` is presigned for 15 min: refetch on a player error, not on focus. */
export function useAlertDetail(id: string | null) {
  return useQuery({
    queryKey: queryKeys.emergency.alert(id ?? ''),
    queryFn: ({ signal }) => getAlert(id as string, signal),
    enabled: id !== null,
    refetchOnWindowFocus: false,
  })
}

export type HistoryFilters = Omit<HistoryQuery, 'cursor' | 'limit'>

/** GET /history with cursor "Load more" (R8). */
export function useHistory(filters: HistoryFilters, enabled = true) {
  return useInfiniteQuery({
    queryKey: queryKeys.emergency.history({
      from: filters.from ?? undefined,
      to: filters.to ?? undefined,
      branch: filters.branch ?? undefined,
      status: filters.status ?? undefined,
    }),
    queryFn: ({ pageParam, signal }) =>
      getHistory({ ...filters, limit: HISTORY_PAGE_LIMIT, cursor: pageParam ?? undefined }, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled,
  })
}

/** Lifecycle POSTs (§19.5). The caller maps errors with `describeProblem`; no automatic retry. */
export function useLifecycle(alertId: string, onView: (view: AlertView) => void) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ action, body }: { action: LifecycleAction; body?: LifecycleBody }) =>
      postLifecycle(alertId, action, body),
    onSuccess: (view) => {
      onView(view)
      void qc.invalidateQueries({ queryKey: queryKeys.emergency.alert(alertId) })
    },
  })
}
