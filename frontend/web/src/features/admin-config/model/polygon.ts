/**
 * Small geometry helpers for the zone editor (no turf, task P6-03 §3.3). Positions are GeoJSON
 * `[lng, lat]`. The editor keeps an **open** list of vertices; the ring sent to the server is built
 * from it (rounded to 6 decimals, closed with the rounded first vertex).
 */
export type LngLat = [number, number]

export type PolygonGeometry = {
  type: 'Polygon'
  coordinates: number[][][]
}

/** §21.1: 4–500 positions per ring, the closing one included → 3–499 vertices. */
export const MIN_VERTICES = 3
export const MAX_VERTICES = 499

export type PolygonIssue = 'TOO_FEW' | 'TOO_MANY' | 'OUT_OF_RANGE' | 'CROSSING' | 'NO_AREA'

export const roundCoord = (n: number): number => Math.round(n * 1e6) / 1e6

const same = (a: LngLat, b: LngLat) => a[0] === b[0] && a[1] === b[1]

/** Rounded, without consecutive duplicates (also first = last). */
function normalise(vertices: readonly LngLat[]): LngLat[] {
  const out: LngLat[] = []
  for (const [lng, lat] of vertices) {
    const p: LngLat = [roundCoord(lng), roundCoord(lat)]
    if (out.length === 0 || !same(out[out.length - 1]!, p)) out.push(p)
  }
  while (out.length > 1 && same(out[0]!, out[out.length - 1]!)) out.pop()
  return out
}

function orient(a: LngLat, b: LngLat, c: LngLat): number {
  const v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
  return v > 0 ? 1 : v < 0 ? -1 : 0
}

/**
 * True when segment p1–p2 and p3–p4 **properly** cross (each one's ends lie strictly on both
 * sides of the other). Touching at a point and collinear overlap are not flagged here: the server
 * (`ST_IsValid`) rejects those with `422 INVALID_GEOMETRY`, which the dialog shows under the map.
 */
export function segmentsCross(p1: LngLat, p2: LngLat, p3: LngLat, p4: LngLat): boolean {
  return orient(p1, p2, p3) * orient(p1, p2, p4) < 0 && orient(p3, p4, p1) * orient(p3, p4, p2) < 0
}

/** Two non-adjacent edges of the closed ring cross (the "bow-tie" check). */
export function isSelfCrossing(vertices: readonly LngLat[]): boolean {
  const v = normalise(vertices)
  const n = v.length
  if (n < 4) return false
  for (let i = 0; i < n; i++) {
    const a1 = v[i]!
    const a2 = v[(i + 1) % n]!
    for (let j = i + 2; j < n; j++) {
      if (i === 0 && j === n - 1) continue // edges sharing the first vertex
      if (segmentsCross(a1, a2, v[j]!, v[(j + 1) % n]!)) return true
    }
  }
  return false
}

/** Shoelace area in degrees² (only its sign / zero-ness matters). */
function area(v: readonly LngLat[]): number {
  let sum = 0
  for (let i = 0; i < v.length; i++) {
    const a = v[i]!
    const b = v[(i + 1) % v.length]!
    sum += a[0] * b[1] - b[0] * a[1]
  }
  return sum / 2
}

/** First rule the shape breaks (same rules as the server, §21.1), or null. */
export function checkPolygon(vertices: readonly LngLat[]): PolygonIssue | null {
  const v = normalise(vertices)
  const distinct = new Set(v.map(([lng, lat]) => `${lng},${lat}`)).size
  if (distinct < MIN_VERTICES) return 'TOO_FEW'
  if (v.length > MAX_VERTICES) return 'TOO_MANY'
  if (v.some(([lng, lat]) => !(lng >= -180 && lng <= 180 && lat >= -90 && lat <= 90))) return 'OUT_OF_RANGE'
  if (isSelfCrossing(v)) return 'CROSSING'
  if (area(v) === 0) return 'NO_AREA'
  return null
}

/** The request body's `boundary`: one closed ring, 6-decimal coordinates. */
export function boundaryFromVertices(vertices: readonly LngLat[]): PolygonGeometry {
  const v = normalise(vertices)
  return { type: 'Polygon', coordinates: [[...v, v[0]!].map(([lng, lat]) => [lng, lat])] }
}

/** Open vertex list from a ring (drops the closing position when first = last). */
export function ringToVertices(ring: readonly (readonly number[])[]): LngLat[] {
  const v = ring.map((p) => [p[0]!, p[1]!] as LngLat)
  if (v.length > 1 && same(v[0]!, v[v.length - 1]!)) v.pop()
  return v
}
