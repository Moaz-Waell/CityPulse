import type { FeatureCollection, Point, Polygon } from 'geojson'
import type { LayerProps } from 'react-map-gl/maplibre'
import { statusGroupOf, type TicketState, type TicketStatusGroup, ticketRef } from '@/entities/ticket'
import { LAYER_IDS, type CivicPinGroup } from '@/shared/map/layers'

/**
 * Map data and layer definitions for the civic map (P3-04 R4). Pure: colours are passed in
 * (resolved from the design tokens at runtime), so the expressions are unit-tested.
 * Layers added later (P6-02 heatmap) get their own ids next to these and their own source.
 */
export const CIVIC_SOURCE_ID = LAYER_IDS.civicTickets
export const ZONE_SOURCE_ID = 'civic-zone'
export const CIVIC_LAYER = {
  clusters: `${LAYER_IDS.civicTickets}-clusters`,
  clusterCount: `${LAYER_IDS.civicTickets}-cluster-count`,
  pins: `${LAYER_IDS.civicTickets}-pins`,
  selected: `${LAYER_IDS.civicTickets}-selected`,
  zoneOutline: 'civic-zone-outline',
} as const

export const CLUSTER_RADIUS = 40
export const CLUSTER_MAX_ZOOM = 15
/** Above the cluster max zoom, so a selected ticket is a single pin when we fly to it. */
export const SELECT_ZOOM = 16
export const PIN_RADIUS = 7
/** The OpenFreeMap liberty style serves this font stack (checked against its style JSON). */
export const CLUSTER_FONT = ['Noto Sans Bold']

export interface PinProperties {
  id: string
  ref: string
  status: TicketState
  group: TicketStatusGroup
  category: string
}

export interface MapTicket {
  id: string
  status: TicketState
  category_id: number
  location: { lat: number; lng: number }
}

export function ticketsToGeoJson(
  tickets: readonly MapTicket[],
  categoryName: (id: number) => string,
): FeatureCollection<Point, PinProperties> {
  return {
    type: 'FeatureCollection',
    features: tickets.map((t) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [t.location.lng, t.location.lat] },
      properties: {
        id: t.id,
        ref: ticketRef(t.id),
        status: t.status,
        group: statusGroupOf(t.status),
        category: categoryName(t.category_id),
      },
    })),
  }
}

export function zoneToGeoJson(boundary: Polygon | null): FeatureCollection<Polygon> {
  return {
    type: 'FeatureCollection',
    features: boundary ? [{ type: 'Feature', geometry: boundary, properties: {} }] : [],
  }
}

export interface MapColors {
  pins: Record<CivicPinGroup, string>
  surface: string
  cluster: string
  onCluster: string
  zone: string
}

const groupColor = (pins: Record<CivicPinGroup, string>) =>
  [
    'match',
    ['get', 'group'],
    'open',
    pins.open,
    'inWork',
    pins.inWork,
    'fixed',
    pins.fixed,
    'disputed',
    pins.disputed,
    pins.closed,
  ] as const

const isCluster = ['has', 'point_count'] as const
const notCluster = ['!', ['has', 'point_count']] as const

/** The selected pin: same colour, 1.2× radius, 2 px `surface` outline (DESIGN_SYSTEM §6). */
export function selectedFilter(selectedId: string | null) {
  return ['all', notCluster, ['==', ['get', 'id'], selectedId ?? '']] as const
}

export function civicLayers(colors: MapColors, selectedId: string | null): Record<keyof typeof CIVIC_LAYER, LayerProps> {
  return {
    clusters: {
      id: CIVIC_LAYER.clusters,
      type: 'circle',
      filter: isCluster as never,
      paint: {
        'circle-color': colors.cluster,
        'circle-radius': ['step', ['get', 'point_count'], 14, 10, 18, 50, 22] as never,
        'circle-stroke-width': 2,
        'circle-stroke-color': colors.surface,
      },
    },
    clusterCount: {
      id: CIVIC_LAYER.clusterCount,
      type: 'symbol',
      filter: isCluster as never,
      layout: { 'text-field': ['get', 'point_count_abbreviated'] as never, 'text-font': CLUSTER_FONT, 'text-size': 12 },
      paint: { 'text-color': colors.onCluster },
    },
    pins: {
      id: CIVIC_LAYER.pins,
      type: 'circle',
      filter: notCluster as never,
      paint: {
        'circle-color': groupColor(colors.pins) as never,
        'circle-radius': PIN_RADIUS,
        'circle-stroke-width': 1,
        'circle-stroke-color': colors.surface,
      },
    },
    selected: {
      id: CIVIC_LAYER.selected,
      type: 'circle',
      filter: selectedFilter(selectedId) as never,
      paint: {
        'circle-color': groupColor(colors.pins) as never,
        'circle-radius': PIN_RADIUS * 1.2,
        'circle-stroke-width': 2,
        'circle-stroke-color': colors.surface,
      },
    },
    zoneOutline: {
      id: CIVIC_LAYER.zoneOutline,
      type: 'line',
      paint: { 'line-color': colors.zone, 'line-width': 2, 'line-dasharray': [2, 1] },
    },
  }
}
