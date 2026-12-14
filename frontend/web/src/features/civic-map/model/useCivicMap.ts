import { useCallback, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { MapRef } from 'react-map-gl/maplibre'
import { categoryLabel } from '@/entities/ticket'
import { useSession } from '@/shared/auth/session'
import type { TicketListItem } from '../api/civicApi'
import { useCategories, useTickets, useZones } from '../api/queries'
import { type Bounds, formatBbox, type MapView } from './filters'
import { SELECT_ZOOM } from './mapData'
import type { SortContext } from './sortTickets'
import { useCivicFilters } from './useCivicFilters'

/**
 * Everything the civic map page needs, in one place (R1–R6): URL state, queries, lookups,
 * viewport bbox and "select + fly to the pin". The page only lays the pieces out.
 */
export function useCivicMap() {
  const { t } = useTranslation()
  const role = useSession((s) => s.user?.role)
  const isManager = role === 'MANAGER'
  const url = useCivicFilters()
  const { filters, setView, select } = url
  const [bbox, setBbox] = useState<string | null>(null)
  const mapRef = useRef<MapRef | null>(null)

  const categories = useCategories()
  const zones = useZones(isManager)
  const tickets = useTickets(filters, bbox)

  const ctx: SortContext = useMemo(() => {
    const zoneNames = new Map((zones.data ?? []).map((z) => [z.id, z.name]))
    return {
      // The label the triage page shows; a category without one keeps its API name (P7-04 R10).
      categoryName: (id) => categoryLabel((key) => t(key), categories.data, id),
      // DISPATCHER has no /zones: show the id (R5).
      zoneLabel: (id) => (id === null ? '' : (zoneNames.get(id) ?? String(id))),
    }
  }, [t, categories.data, zones.data])

  const zoneBoundary = useMemo(() => {
    if (!isManager || filters.zoneId === null) return null
    return zones.data?.find((z) => z.id === filters.zoneId)?.boundary ?? null
  }, [isManager, filters.zoneId, zones.data])

  const onViewChange = useCallback(
    (bounds: Bounds, view: MapView) => {
      setBbox(formatBbox(bounds))
      setView(view)
    },
    [setView],
  )

  /** Table row → select + fly past the cluster zoom so the selected pin is visible. */
  const selectAndFly = useCallback(
    (ticket: TicketListItem) => {
      select(ticket.id)
      const map = mapRef.current
      if (map) {
        map.flyTo({
          center: [ticket.location.lng, ticket.location.lat],
          zoom: Math.max(map.getZoom(), SELECT_ZOOM),
        })
      }
    },
    [select],
  )

  return {
    ...url,
    isManager,
    mapRef,
    categories,
    zones,
    tickets,
    ctx,
    zoneBoundary,
    onViewChange,
    selectAndFly,
  }
}
