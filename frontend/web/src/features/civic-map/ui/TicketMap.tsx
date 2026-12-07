import type { GeoJSONSource } from 'maplibre-gl'
import { type RefObject, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Layer, type MapLayerMouseEvent, type MapRef, Popup, Source } from 'react-map-gl/maplibre'
import type { TicketState } from '@/entities/ticket'
import type { Point, Polygon } from 'geojson'
import { CpMapContainer, useThemeStore } from '@/shared/design-system'
import { resolvePinColors, resolveTokenColor } from '@/shared/map/layers'
import { type Bounds, type MapView } from '../model/filters'
import {
  CIVIC_LAYER,
  CIVIC_SOURCE_ID,
  civicLayers,
  CLUSTER_MAX_ZOOM,
  CLUSTER_RADIUS,
  type MapColors,
  type MapTicket,
  ticketsToGeoJson,
  ZONE_SOURCE_ID,
  zoneToGeoJson,
} from '../model/mapData'

/** `moveend` → bbox/URL updates are debounced by 300 ms (R2). */
export const MOVE_DEBOUNCE_MS = 300

export interface TicketMapProps {
  tickets: readonly MapTicket[]
  categoryName: (id: number) => string
  selectedId: string | null
  onSelect: (id: string) => void
  initialView: MapView
  /** Called once the map has loaded and after every move (debounced). */
  onViewChange: (bounds: Bounds, view: MapView) => void
  /** Selected zone outline (MANAGER only). */
  zoneBoundary: Polygon | null
  mapRef: RefObject<MapRef | null>
}

interface Hover {
  lng: number
  lat: number
  ref: string
  category: string
  status: TicketState
}

function readColors(): MapColors {
  return {
    pins: resolvePinColors(),
    surface: resolveTokenColor('--cp-surface'),
    cluster: resolveTokenColor('--cp-primary'),
    onCluster: resolveTokenColor('--cp-on-primary'),
    zone: resolveTokenColor('--cp-primary'),
  }
}

function readBounds(map: MapRef): { bounds: Bounds; view: MapView } {
  const b = map.getBounds()
  const c = map.getCenter()
  return {
    bounds: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()],
    view: { latitude: c.lat, longitude: c.lng, zoom: map.getZoom() },
  }
}

/**
 * Clustered ticket pins coloured by CpMapPin status group (R4). Clicking a cluster zooms in;
 * clicking a pin selects the ticket. MapLibre paint cannot read CSS variables, so the token
 * colours are resolved when the theme changes.
 */
export function TicketMap({
  tickets,
  categoryName,
  selectedId,
  onSelect,
  initialView,
  onViewChange,
  zoneBoundary,
  mapRef,
}: TicketMapProps) {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  // Resolved after the theme attribute is applied (tokens.css switches on data-theme).
  const colors = useMemo(() => readColors(), [theme]) // eslint-disable-line react-hooks/exhaustive-deps
  const layers = useMemo(() => civicLayers(colors, selectedId), [colors, selectedId])
  const data = useMemo(() => ticketsToGeoJson(tickets, categoryName), [tickets, categoryName])
  const zoneData = useMemo(() => zoneToGeoJson(zoneBoundary), [zoneBoundary])
  const [hover, setHover] = useState<Hover | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current)
  }, [])

  const emitView = () => {
    const map = mapRef.current
    if (!map) return
    const { bounds, view } = readBounds(map)
    onViewChange(bounds, view)
  }

  const onMoveEnd = () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(emitView, MOVE_DEBOUNCE_MS)
  }

  const onClick = async (e: MapLayerMouseEvent) => {
    const feature = e.features?.[0]
    const map = mapRef.current
    if (!feature || !map) return
    if (feature.layer.id === CIVIC_LAYER.clusters) {
      const source = map.getSource(CIVIC_SOURCE_ID) as GeoJSONSource | undefined
      const clusterId = feature.properties?.cluster_id as number | undefined
      if (!source || clusterId === undefined) return
      const zoom = await source.getClusterExpansionZoom(clusterId)
      const [lng, lat] = (feature.geometry as Point).coordinates as [number, number]
      map.easeTo({ center: [lng, lat], zoom })
      return
    }
    const id = feature.properties?.id as string | undefined
    if (id) onSelect(id)
  }

  const onMouseMove = (e: MapLayerMouseEvent) => {
    const feature = e.features?.find((f) => f.layer.id === CIVIC_LAYER.pins || f.layer.id === CIVIC_LAYER.selected)
    if (!feature) {
      setHover(null)
      return
    }
    const [lng, lat] = (feature.geometry as Point).coordinates as [number, number]
    const p = feature.properties as { ref: string; category: string; status: TicketState }
    setHover((h) => (h?.ref === p.ref ? h : { lng, lat, ref: p.ref, category: p.category, status: p.status }))
  }

  return (
    <CpMapContainer
      mapRef={mapRef}
      initialViewState={initialView}
      interactiveLayerIds={[CIVIC_LAYER.clusters, CIVIC_LAYER.pins, CIVIC_LAYER.selected]}
      cursor={hover ? 'pointer' : undefined}
      onLoad={emitView}
      onMoveEnd={onMoveEnd}
      onClick={(e) => void onClick(e)}
      onMouseMove={onMouseMove}
      onMouseLeave={() => setHover(null)}
    >
      <Source id={ZONE_SOURCE_ID} type="geojson" data={zoneData}>
        <Layer {...layers.zoneOutline} />
      </Source>
      <Source
        id={CIVIC_SOURCE_ID}
        type="geojson"
        data={data}
        cluster
        clusterRadius={CLUSTER_RADIUS}
        clusterMaxZoom={CLUSTER_MAX_ZOOM}
      >
        <Layer {...layers.clusters} />
        <Layer {...layers.clusterCount} />
        <Layer {...layers.pins} />
        <Layer {...layers.selected} />
      </Source>
      {hover ? (
        <Popup longitude={hover.lng} latitude={hover.lat} anchor="bottom" offset={12} closeButton={false} closeOnClick={false}>
          <div className="flex flex-col gap-0.5 text-caption text-text" data-testid="pin-tooltip">
            <span className="font-mono text-mono tnum">{hover.ref}</span>
            <span>{hover.category}</span>
            <span className="text-text-muted">{t(`status.ticket.${hover.status}`)}</span>
          </div>
        </Popup>
      ) : null}
    </CpMapContainer>
  )
}
