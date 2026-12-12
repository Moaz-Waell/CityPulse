import type { FeatureCollection, Polygon } from 'geojson'
import { type RefObject, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Layer, type MapRef, Source } from 'react-map-gl/maplibre'
import { boundsOf, CpMapContainer, type EditorLngLat, useThemeStore } from '@/shared/design-system'
import { resolveTokenColor } from '@/shared/map/layers'
import type { Zone } from '../api/adminConfigApi'

export const ZONES_SOURCE_ID = 'admin-zones'
export const ZONE_LAYER = {
  selectedFill: 'admin-zones-selected-fill',
  active: 'admin-zones-active',
  inactive: 'admin-zones-inactive',
} as const

export function zonesGeoJson(zones: readonly Zone[]): FeatureCollection<Polygon, { id: number; active: boolean }> {
  return {
    type: 'FeatureCollection',
    features: zones.map((z) => ({
      type: 'Feature',
      geometry: { type: 'Polygon', coordinates: z.boundary.coordinates },
      properties: { id: z.id, active: z.is_active },
    })),
  }
}

export const zoneBounds = (zones: readonly Zone[]) =>
  boundsOf(zones.flatMap((z) => (z.boundary.coordinates[0] ?? []).map((p) => [p[0]!, p[1]!] as EditorLngLat)))

/**
 * R4 overview: every zone outline — active solid `primary`, inactive dashed `text-muted`; the
 * zone picked with "Show on map" is filled.
 */
export function ZonesOverviewMap({
  zones,
  selectedId,
  mapRef,
}: {
  zones: readonly Zone[]
  selectedId: number | null
  mapRef: RefObject<MapRef | null>
}) {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  const colors = useMemo(
    () => ({ primary: resolveTokenColor('--cp-primary'), muted: resolveTokenColor('--cp-text-muted') }),
    [theme], // eslint-disable-line react-hooks/exhaustive-deps
  )
  const data = useMemo(() => zonesGeoJson(zones), [zones])
  const [initialView] = useState(() => {
    const b = zoneBounds(zones)
    return b ? { bounds: b, fitBoundsOptions: { padding: 48, maxZoom: 15 } } : undefined
  })

  return (
    <figure className="flex flex-col gap-2" aria-label={t('admin.zones.mapLabel')}>
      <div className="aspect-video w-full overflow-hidden rounded-md border border-border">
        <CpMapContainer mapRef={mapRef} initialViewState={initialView}>
          <Source id={ZONES_SOURCE_ID} type="geojson" data={data}>
            <Layer
              id={ZONE_LAYER.selectedFill}
              type="fill"
              filter={['==', ['get', 'id'], selectedId ?? -1]}
              paint={{ 'fill-color': colors.primary, 'fill-opacity': 0.12 }}
            />
            <Layer
              id={ZONE_LAYER.active}
              type="line"
              filter={['==', ['get', 'active'], true]}
              paint={{ 'line-color': colors.primary, 'line-width': ['case', ['==', ['get', 'id'], selectedId ?? -1], 3, 2] }}
            />
            <Layer
              id={ZONE_LAYER.inactive}
              type="line"
              filter={['==', ['get', 'active'], false]}
              paint={{ 'line-color': colors.muted, 'line-width': 2, 'line-dasharray': [2, 2] }}
            />
          </Source>
        </CpMapContainer>
      </div>
      <figcaption className="flex flex-wrap gap-4 text-caption text-text-muted">
        <span className="inline-flex items-center gap-2">
          <span aria-hidden className="inline-block w-6 border-t-2 border-primary" />
          {t('admin.zones.legendActive')}
        </span>
        <span className="inline-flex items-center gap-2">
          <span aria-hidden className="inline-block w-6 border-t-2 border-dashed border-text-muted" />
          {t('admin.zones.legendInactive')}
        </span>
      </figcaption>
    </figure>
  )
}
