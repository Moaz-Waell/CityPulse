import { type QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import { QUEUE_REFETCH_MS, type QueueFilters, queueQuery, TAB_STATUS } from '../model/queue'
import {
  assignCrew,
  type AssignmentBody,
  getCategories,
  getCrews,
  getTicket,
  getTicketPage,
  getZones,
  type RejectBody,
  rejectTicket,
  type TriageBody,
  triageTicket,
} from './triageApi'

/**
 * One tab of the queue: 50 per page, "Load more" follows `next_cursor`. Refetches every 30 s
 * while the browser tab is visible. `scope: 'triage'` keeps this infinite cache apart from the
 * civic map's list under the same `['civic', 'tickets']` prefix (both refresh after an action).
 */
export function useTriageQueue(filters: QueueFilters) {
  return useInfiniteQuery({
    queryKey: queryKeys.civic.tickets({
      scope: 'triage',
      status: TAB_STATUS[filters.tab],
      category_id: filters.categoryId ?? undefined,
      zone_id: filters.zoneId ?? undefined,
    }),
    queryFn: ({ pageParam, signal }) => getTicketPage(queueQuery(filters, pageParam), signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    refetchInterval: QUEUE_REFETCH_MS,
    refetchIntervalInBackground: false,
  })
}

export function useTriageTicket(id: string | null) {
  return useQuery({
    queryKey: queryKeys.civic.ticket(id ?? ''),
    queryFn: ({ signal }) => getTicket(id as string, signal),
    enabled: id !== null,
    // Presigned URLs live 15 min; an image error triggers the refetch (one per ticket).
    refetchOnWindowFocus: false,
  })
}

export function useCategories() {
  return useQuery({ queryKey: queryKeys.civic.categories(), queryFn: ({ signal }) => getCategories(signal), staleTime: 60_000 })
}

export function useZones() {
  return useQuery({ queryKey: queryKeys.civic.zones(), queryFn: ({ signal }) => getZones(signal), staleTime: 60_000 })
}

/** Crews change rarely: cached 60 s (R3). */
export function useCrews(enabled = true) {
  return useQuery({
    queryKey: queryKeys.civic.crews(),
    queryFn: ({ signal }) => getCrews(signal),
    staleTime: 60_000,
    enabled,
  })
}

/** After an action (or a "state moved" problem): the ticket and every ticket list refetch. */
export function refreshTicket(queryClient: QueryClient, id: string): Promise<unknown> {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: queryKeys.civic.ticket(id) }),
    queryClient.invalidateQueries({ queryKey: ['civic', 'tickets'] }),
  ])
}

export function useTriageActions(id: string) {
  const queryClient = useQueryClient()
  const onSuccess = () => void refreshTicket(queryClient, id)
  return {
    triage: useMutation({ mutationFn: (body: TriageBody) => triageTicket(id, body), onSuccess }),
    reject: useMutation({ mutationFn: (body: RejectBody) => rejectTicket(id, body), onSuccess }),
    assign: useMutation({ mutationFn: (body: AssignmentBody) => assignCrew(id, body), onSuccess }),
  }
}
