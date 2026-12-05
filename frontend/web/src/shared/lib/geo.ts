/** Coordinates use `{ lat, lng }` everywhere in the API (CLAUDE.md §5). */
export interface LatLng {
  lat: number
  lng: number
}

export const CAIRO: Readonly<LatLng> = { lat: 30.0444, lng: 31.2357 }
export const DEFAULT_ZOOM = 11

const EARTH_RADIUS_M = 6_371_008.8
const toRad = (deg: number) => (deg * Math.PI) / 180

/** Great-circle distance in metres (haversine). */
export function distanceMeters(a: LatLng, b: LatLng): number {
  const dLat = toRad(b.lat - a.lat)
  const dLng = toRad(b.lng - a.lng)
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLng / 2) ** 2
  return 2 * EARTH_RADIUS_M * Math.asin(Math.sqrt(h))
}

export function isValidLatLng(p: LatLng): boolean {
  return Number.isFinite(p.lat) && Number.isFinite(p.lng) && Math.abs(p.lat) <= 90 && Math.abs(p.lng) <= 180
}

/** MapLibre uses [lng, lat] order. */
export function toLngLat(p: LatLng): [number, number] {
  return [p.lng, p.lat]
}

export function formatLatLng(p: LatLng, digits = 5): string {
  return `${p.lat.toFixed(digits)}, ${p.lng.toFixed(digits)}`
}
