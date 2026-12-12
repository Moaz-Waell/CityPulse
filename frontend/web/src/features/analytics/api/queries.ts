import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { queryKeys } from '@/shared/api/queryKeys'
import { retryWaitSeconds } from '@/shared/api/retryWait'
import { ANALYTICS_REFRESH_MS } from '../model/filters'
import { DISPUTES_KPI_LIMIT } from '../model/mappers'
import {
  getCategories,
  getCrewRatings,
  getCrews,
  getHeatmap,
  getOpenDisputes,
  getResponseTimes,
  type GroupBy,
  type HeatmapQuery,
  type Window,
} from './analyticsApi'

/** §18 wait rule between automatic retries of a retryable problem (503: `Retry-After`, capped 30 s). */
const retryDelay = (attempt: number, error: Error) => retryWaitSeconds(error, attempt) * 1000

/** Views refresh every 5 min (§20.5): no point asking more often. */
const ANALYTICS_STALE_MS = 60_000

const heatmapKey = (query: HeatmapQuery) =>
  queryKeys.civic.analytics('heatmap', {
    from: query.window?.from,
    to: query.window?.to,
    category_id: query.categoryId ?? undefined,
    bbox: query.bbox ?? undefined,
  })

const VIEW_QUERY: HeatmapQuery = { window: null, categoryId: null, bbox: null }

/**
 * The KPI "open defects" call: the view, no window, no category, no bbox (R2). Same key as the
 * panel's first call in "open now" mode, so the page sends it once.
 */
export function useOpenDefectsKpi() {
  return useQuery({
    queryKey: heatmapKey(VIEW_QUERY),
    queryFn: ({ signal }) => getHeatmap(VIEW_QUERY, signal),
    staleTime: ANALYTICS_STALE_MS,
    refetchInterval: ANALYTICS_REFRESH_MS,
    retryDelay,
  })
}

/**
 * The heatmap panel. Until the map reports its bounds (`bbox` null: style still loading, or the
 * tile server unreachable) it asks without a bbox, so the legend, notes and the screen-reader
 * list never wait on the basemap.
 */
export function useHeatmap(query: HeatmapQuery) {
  return useQuery({
    queryKey: heatmapKey(query),
    queryFn: ({ signal }) => getHeatmap(query, signal),
    placeholderData: keepPreviousData,
    staleTime: ANALYTICS_STALE_MS,
    // Windowless ("open now") keys never change, so they refetch with the view; windowed keys
    // move with the page window instead.
    refetchInterval: query.window ? false : ANALYTICS_REFRESH_MS,
    retryDelay,
  })
}

export function useResponseTimes(groupBy: GroupBy, window: Window) {
  return useQuery({
    queryKey: queryKeys.civic.analytics('response-times', { group_by: groupBy, ...window }),
    queryFn: ({ signal }) => getResponseTimes(groupBy, window, signal),
    placeholderData: keepPreviousData,
    staleTime: ANALYTICS_STALE_MS,
    retryDelay,
  })
}

export function useCrewRatings(window: Window) {
  return useQuery({
    queryKey: queryKeys.civic.analytics('crew-ratings', { ...window }),
    queryFn: ({ signal }) => getCrewRatings(window, signal),
    placeholderData: keepPreviousData,
    staleTime: ANALYTICS_STALE_MS,
    retryDelay,
  })
}

/** Number of OPEN disputes, up to 100 (the tile shows 99+). */
export function useOpenDisputeCount() {
  return useQuery({
    queryKey: queryKeys.civic.disputes({ scope: 'kpi', limit: DISPUTES_KPI_LIMIT }),
    queryFn: ({ signal }) => getOpenDisputes(DISPUTES_KPI_LIMIT, signal),
    select: (page) => page.items.length,
    retryDelay,
  })
}

export function useCrewNames() {
  return useQuery({ queryKey: queryKeys.civic.crews(), queryFn: ({ signal }) => getCrews(signal), staleTime: 60_000 })
}

/** `includeInactive` (MANAGER): retired categories still name old rows in the charts. */
export function useCategories(includeInactive: boolean) {
  return useQuery({
    queryKey: includeInactive ? [...queryKeys.civic.categories(), { include_inactive: true }] : queryKeys.civic.categories(),
    queryFn: ({ signal }) => getCategories(includeInactive, signal),
    staleTime: 60_000,
  })
}
