import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import { type CivicFilters, ticketQuery } from '../model/filters'
import { fetchAllPages, PAGE_LIMIT } from '../model/pagination'
import { getCategories, getTicket, getTicketPage, getZones, type TicketListItem } from './civicApi'
import { statesForGroups } from '@/entities/ticket'

export const TICKETS_REFETCH_MS = 30_000

export function useCategories() {
  return useQuery({
    queryKey: queryKeys.civic.categories(),
    queryFn: ({ signal }) => getCategories(signal),
    staleTime: 60_000,
  })
}

/** `enabled` is false for a DISPATCHER: the request is never sent (R2). */
export function useZones(enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.civic.zones(),
    queryFn: ({ signal }) => getZones(signal),
    staleTime: 60_000,
    enabled,
  })
}

/**
 * Filters + viewport bbox (null while the map has no bounds yet; ignored when `inView` is off).
 * Refetches every 30 s while the tab is visible (TanStack pauses intervals in background tabs).
 */
export function useTickets(filters: CivicFilters, bbox: string | null) {
  const states = statesForGroups(filters.groups)
  const effectiveBbox = filters.inView ? bbox : null
  return useQuery({
    queryKey: queryKeys.civic.tickets({
      status: states.join(','),
      category_id: filters.categoryId ?? undefined,
      zone_id: filters.zoneId ?? undefined,
      bbox: effectiveBbox ?? undefined,
    }),
    queryFn: ({ signal }) =>
      fetchAllPages<TicketListItem>((cursor) =>
        getTicketPage(ticketQuery(filters, effectiveBbox, PAGE_LIMIT, cursor), signal),
      ),
    // No group selected → nothing to ask for; in-view mode waits for the first map bounds.
    enabled: states.length > 0 && (!filters.inView || bbox !== null),
    placeholderData: keepPreviousData,
    refetchInterval: TICKETS_REFETCH_MS,
    refetchIntervalInBackground: false,
  })
}

export function useTicketDetail(id: string | null) {
  return useQuery({
    queryKey: queryKeys.civic.ticket(id ?? ''),
    queryFn: ({ signal }) => getTicket(id as string, signal),
    enabled: id !== null,
    // Presigned URLs live 15 min; a refetch is triggered by an image error (R6), not by focus.
    refetchOnWindowFocus: false,
  })
}
