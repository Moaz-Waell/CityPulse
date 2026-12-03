import type { Theme } from '@/shared/design-system/theme'
import { CAIRO, DEFAULT_ZOOM } from '@/shared/lib/geo'

/** OpenFreeMap "liberty" style — free, no token (ADR-012). */
export const DEFAULT_MAP_STYLE_URL = 'https://tiles.openfreemap.org/styles/liberty'

export const MAP_STYLE_URL: string = import.meta.env.VITE_MAP_STYLE_URL || DEFAULT_MAP_STYLE_URL

/** Always visible, even if a custom style omits it (ADR-012 decision 4). */
export const OSM_ATTRIBUTION = '© OpenStreetMap contributors'

export const INITIAL_VIEW = {
  latitude: CAIRO.lat,
  longitude: CAIRO.lng,
  zoom: DEFAULT_ZOOM,
} as const

/**
 * Style per theme. Same style for both modes for now; a dark OpenFreeMap style can be
 * plugged in here later without touching any map screen.
 */
export function mapStyleFor(theme: Theme, base: string = MAP_STYLE_URL): string {
  return theme === 'dark' ? base : base
}
