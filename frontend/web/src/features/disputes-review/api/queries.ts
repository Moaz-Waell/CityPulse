import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import { BADGE_LIMIT, BADGE_REFETCH_MS } from '../model/badge'
import { type DecisionBody, decideDispute, type DisputeStatus, getCategories, getCrews, getDisputes } from './disputesApi'

export const LIST_LIMIT = 20

/** The disputes list for one status chip: 20 per page, "Load more" follows `next_cursor`. */
export function useDisputes(status: DisputeStatus) {
  return useInfiniteQuery({
    queryKey: queryKeys.civic.disputes({ scope: 'list', status }),
    queryFn: ({ pageParam, signal }) => getDisputes(status, LIST_LIMIT, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    // Presigned URLs live 15 min; an image error triggers one refetch for fresh ones (R5).
    refetchOnWindowFocus: false,
  })
}

/**
 * The open-disputes poll behind the nav badge (R7, §20.6): every 30 s while the browser tab is
 * visible. `enabled` is false for anyone but a MANAGER, so a DISPATCHER never sends it.
 */
export function useOpenDisputesPoll(enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.civic.disputes({ scope: 'badge' }),
    queryFn: ({ signal }) => getDisputes('OPEN', BADGE_LIMIT, null, signal),
    enabled,
    refetchInterval: BADGE_REFETCH_MS,
    refetchIntervalInBackground: false,
  })
}

export function useCrews() {
  return useQuery({ queryKey: queryKeys.civic.crews(), queryFn: ({ signal }) => getCrews(signal), staleTime: 60_000 })
}

export function useCategories() {
  return useQuery({ queryKey: queryKeys.civic.categories(), queryFn: ({ signal }) => getCategories(signal), staleTime: 60_000 })
}

/** Refetch every disputes query (list + badge) and the ticket lists (the ticket moved). */
export function useRefreshDisputes() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['civic', 'disputes'] }),
      queryClient.invalidateQueries({ queryKey: ['civic', 'tickets'] }),
    ])
}

export function useDecision(disputeId: string, ticketId: string) {
  const queryClient = useQueryClient()
  const refresh = useRefreshDisputes()
  return useMutation({
    mutationFn: (body: DecisionBody) => decideDispute(disputeId, body),
    onSuccess: () => {
      void refresh()
      void queryClient.invalidateQueries({ queryKey: queryKeys.civic.ticket(ticketId) })
    },
  })
}
