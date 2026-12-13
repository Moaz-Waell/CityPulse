import { ringToVertices, type LngLat } from './polygon'

export type PasteError = 'BAD_JSON' | 'NOT_POLYGON' | 'HOLES' | 'BAD_POSITIONS'
export type PasteResult = { ok: true; vertices: LngLat[] } | { ok: false; error: PasteError }

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)

const isPosition = (p: unknown): p is number[] =>
  Array.isArray(p) && p.length >= 2 && Number.isFinite(p[0]) && Number.isFinite(p[1]) && typeof p[0] === 'number'

/**
 * "Paste GeoJSON" (R4): a `Polygon`, or a `Feature` whose geometry is one. Only the outer ring is
 * taken; holes are refused (M3 zones have none, §21.1). The rules on the shape itself run later.
 */
export function parsePastedGeoJson(text: string): PasteResult {
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    return { ok: false, error: 'BAD_JSON' }
  }
  const geometry = isObject(value) && value.type === 'Feature' ? value.geometry : value
  if (!isObject(geometry) || geometry.type !== 'Polygon') return { ok: false, error: 'NOT_POLYGON' }
  const rings = geometry.coordinates
  if (!Array.isArray(rings) || rings.length === 0) return { ok: false, error: 'BAD_POSITIONS' }
  if (rings.length > 1) return { ok: false, error: 'HOLES' }
  const ring: unknown = rings[0]
  if (!Array.isArray(ring) || !ring.every(isPosition)) return { ok: false, error: 'BAD_POSITIONS' }
  return { ok: true, vertices: ringToVertices(ring) }
}
