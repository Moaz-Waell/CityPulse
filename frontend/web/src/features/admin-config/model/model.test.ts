import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import { parsePastedGeoJson } from './geojson'
import { categoryPatch, departmentPatch, zonePatch } from './patch'
import {
  boundaryFromVertices,
  checkPolygon,
  isSelfCrossing,
  ringToVertices,
  roundCoord,
  segmentsCross,
  type LngLat,
} from './polygon'
import { canRetry, describeConfigProblem } from './problems'
import { validateCode, validateName, validateSlaHours, validateSortOrder } from './validators'

const SQUARE: LngLat[] = [
  [31.23, 30.04],
  [31.24, 30.04],
  [31.24, 30.05],
  [31.23, 30.05],
]
const BOW_TIE: LngLat[] = [
  [31.23, 30.04],
  [31.24, 30.05],
  [31.24, 30.04],
  [31.23, 30.05],
]

describe('validators (architecture §21.1)', () => {
  it.each(['PARKS_MAINT', 'AB', 'R2D2', 'A_' + 'B'.repeat(38)])('accepts code %s', (code) => {
    expect(validateCode(code)).toBeNull()
  })
  it.each([
    ['', 'admin.common.errors.required'],
    ['A', 'admin.common.errors.codeFormat'],
    ['parks', 'admin.common.errors.codeFormat'],
    ['1ROADS', 'admin.common.errors.codeFormat'],
    ['_ROADS', 'admin.common.errors.codeFormat'],
    ['PARKS-MAINT', 'admin.common.errors.codeFormat'],
    ['A' + 'B'.repeat(40), 'admin.common.errors.codeFormat'],
  ])('rejects code %j', (code, key) => {
    expect(validateCode(code)).toBe(key)
  })

  it('name: 1–80 characters after trimming', () => {
    expect(validateName('  Parks  ')).toBeNull()
    expect(validateName('   ')).toBe('admin.common.errors.required')
    expect(validateName('x'.repeat(80))).toBeNull()
    expect(validateName('x'.repeat(81))).toBe('admin.common.errors.nameLength')
  })

  it('SLA hours: whole number 1–720', () => {
    expect(validateSlaHours('1')).toBeNull()
    expect(validateSlaHours('720')).toBeNull()
    expect(validateSlaHours('')).toBe('admin.common.errors.required')
    expect(validateSlaHours('0')).toBe('admin.categories.errors.slaRange')
    expect(validateSlaHours('721')).toBe('admin.categories.errors.slaRange')
    expect(validateSlaHours('2.5')).toBe('admin.categories.errors.slaRange')
    expect(validateSlaHours('abc')).toBe('admin.categories.errors.slaRange')
  })

  it('sort order: optional, whole number 0–32767', () => {
    expect(validateSortOrder('')).toBeNull()
    expect(validateSortOrder('0')).toBeNull()
    expect(validateSortOrder('32767')).toBeNull()
    expect(validateSortOrder('32768')).toBe('admin.categories.errors.sortRange')
    expect(validateSortOrder('-1')).toBe('admin.categories.errors.sortRange')
  })
})

describe('polygon helpers', () => {
  it('rounds to 6 decimals', () => {
    expect(roundCoord(31.2357123456)).toBe(31.235712)
    expect(roundCoord(-0.0000004)).toBe(-0)
  })

  it('segmentsCross: proper crossings only (touching / overlap are left to the server)', () => {
    expect(segmentsCross([0, 0], [2, 2], [0, 2], [2, 0])).toBe(true)
    expect(segmentsCross([0, 0], [1, 1], [2, 2], [3, 3])).toBe(false)
    expect(segmentsCross([0, 0], [2, 0], [1, 0], [3, 0])).toBe(false)
    expect(segmentsCross([0, 0], [1, 0], [0, 1], [1, 1])).toBe(false)
    expect(segmentsCross([0, 0], [2, 0], [1, 0], [1, 1])).toBe(false)
  })

  it('isSelfCrossing: square no, bow-tie yes', () => {
    expect(isSelfCrossing(SQUARE)).toBe(false)
    expect(isSelfCrossing(BOW_TIE)).toBe(true)
    expect(isSelfCrossing(SQUARE.slice(0, 3))).toBe(false)
  })

  it('checkPolygon: the §21.1 rules', () => {
    expect(checkPolygon(SQUARE)).toBeNull()
    expect(checkPolygon(SQUARE.slice(0, 2))).toBe('TOO_FEW')
    expect(checkPolygon([SQUARE[0]!, SQUARE[0]!, SQUARE[1]!])).toBe('TOO_FEW')
    expect(checkPolygon(BOW_TIE)).toBe('CROSSING')
    // Figure-8 touching itself at (1, 1): passes here, ST_IsValid rejects it (AC3 server path).
    expect(checkPolygon([[0, 0], [2, 0], [1, 1], [2, 2], [0, 2], [1, 1]])).toBeNull()
    expect(checkPolygon([[0, 0], [1, 1], [2, 2]])).toBe('NO_AREA')
    expect(checkPolygon([[181, 0], [1, 0], [1, 1]])).toBe('OUT_OF_RANGE')
    expect(checkPolygon([[0, 91], [1, 0], [1, 1]])).toBe('OUT_OF_RANGE')
    const many: LngLat[] = Array.from({ length: 500 }, (_, i) => {
      const a = (2 * Math.PI * i) / 500
      return [31 + 0.01 * Math.cos(a), 30 + 0.01 * Math.sin(a)]
    })
    expect(checkPolygon(many.slice(0, 499))).toBeNull()
    expect(checkPolygon(many)).toBe('TOO_MANY')
  })

  it('boundaryFromVertices: one ring, rounded, closed with the rounded first point', () => {
    const b = boundaryFromVertices([
      [31.2300004, 30.0400004],
      [31.24, 30.04],
      [31.24, 30.05],
    ])
    expect(b).toEqual({
      type: 'Polygon',
      coordinates: [
        [
          [31.23, 30.04],
          [31.24, 30.04],
          [31.24, 30.05],
          [31.23, 30.04],
        ],
      ],
    })
  })

  it('ringToVertices drops the closing position', () => {
    expect(ringToVertices([...SQUARE, SQUARE[0]!])).toEqual(SQUARE)
    expect(ringToVertices(SQUARE)).toEqual(SQUARE)
  })
})

describe('parsePastedGeoJson', () => {
  const ring = [...SQUARE, SQUARE[0]!]
  it('accepts a Polygon', () => {
    expect(parsePastedGeoJson(JSON.stringify({ type: 'Polygon', coordinates: [ring] }))).toEqual({ ok: true, vertices: SQUARE })
  })
  it('accepts a Feature with a Polygon', () => {
    const text = JSON.stringify({ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [ring] } })
    expect(parsePastedGeoJson(text)).toEqual({ ok: true, vertices: SQUARE })
  })
  it('rejects bad JSON, other types, holes and bad positions', () => {
    expect(parsePastedGeoJson('{nope')).toEqual({ ok: false, error: 'BAD_JSON' })
    expect(parsePastedGeoJson('{"type":"Point","coordinates":[1,2]}')).toEqual({ ok: false, error: 'NOT_POLYGON' })
    expect(parsePastedGeoJson('{"type":"Feature","geometry":null}')).toEqual({ ok: false, error: 'NOT_POLYGON' })
    expect(parsePastedGeoJson(JSON.stringify({ type: 'Polygon', coordinates: [ring, ring] }))).toEqual({
      ok: false,
      error: 'HOLES',
    })
    expect(parsePastedGeoJson('{"type":"Polygon","coordinates":[[["a",1],[1,2],[2,2]]]}')).toEqual({
      ok: false,
      error: 'BAD_POSITIONS',
    })
    expect(parsePastedGeoJson('{"type":"Polygon","coordinates":[]}')).toEqual({ ok: false, error: 'BAD_POSITIONS' })
  })
})

describe('PATCH bodies: only changed fields, never null, never code', () => {
  const dept = { id: 1, code: 'ROADS', name: 'Roads', is_active: true, created_at: '2026-12-01T00:00:00Z' }
  it('department', () => {
    expect(departmentPatch(dept, { name: ' Roads ' })).toBeNull()
    expect(departmentPatch(dept, { name: 'Roads & Bridges' })).toEqual({ name: 'Roads & Bridges' })
  })

  const cat = { id: 6, code: 'BENCH', name: 'Bench', department_id: 1, sla_hours: 72, sort_order: 6, is_active: true }
  it('category', () => {
    expect(categoryPatch(cat, { name: 'Bench', departmentId: 1, slaHours: '72', sortOrder: '6' })).toBeNull()
    expect(categoryPatch(cat, { name: 'Bench', departmentId: 2, slaHours: '48', sortOrder: '' })).toEqual({
      department_id: 2,
      sla_hours: 48,
    })
    expect(categoryPatch(cat, { name: 'Broken bench', departmentId: 1, slaHours: '72', sortOrder: '3' })).toEqual({
      name: 'Broken bench',
      sort_order: 3,
    })
  })

  const zone = {
    id: 5,
    name: 'Tahrir',
    is_active: true,
    boundary: { type: 'Polygon' as const, coordinates: [[...SQUARE, SQUARE[0]!]] },
  }
  it('zone: boundary only when the shape changed', () => {
    expect(zonePatch(zone, { name: 'Tahrir', vertices: SQUARE })).toBeNull()
    expect(zonePatch(zone, { name: 'Tahrir Sq', vertices: SQUARE })).toEqual({ name: 'Tahrir Sq' })
    const moved: LngLat[] = [...SQUARE.slice(0, 3), [31.229, 30.051]]
    expect(zonePatch(zone, { name: 'Tahrir', vertices: moved })).toEqual({ boundary: boundaryFromVertices(moved) })
  })
})

describe('describeConfigProblem (R5)', () => {
  const p = (status: number, body: Record<string, unknown> = {}, retryAfter?: number) =>
    new ProblemError({ type: 'x', title: 'T', status, ...body }, retryAfter)

  it('409 CODE_ALREADY_EXISTS → under the code field', () => {
    const d = describeConfigProblem(p(409, { code: 'CODE_ALREADY_EXISTS', detail: 'The code X is already in use.' }), ['code', 'name'])
    expect(d.fields).toEqual({ code: { key: 'admin.common.errors.codeUsed' } })
    expect(d.notice).toBeNull()
  })

  it('422 INVALID_GEOMETRY → under the boundary', () => {
    const d = describeConfigProblem(p(422, { code: 'INVALID_GEOMETRY', errors: [{ field: 'boundary', code: 'INVALID_GEOMETRY' }] }), [
      'name',
      'boundary',
    ])
    expect(d.fields).toEqual({ boundary: { key: 'admin.zones.errors.invalidGeometry' } })
  })

  it('422 VALIDATION_FAILED → each known field under itself, the rest as a notice', () => {
    const d = describeConfigProblem(
      p(422, {
        code: 'VALIDATION_FAILED',
        errors: [
          { field: 'sla_hours', code: 'INVALID', message: 'Must be at most 720.' },
          { field: 'extra', code: 'INVALID', message: 'Not allowed.' },
        ],
      }),
      ['sla_hours'],
    )
    expect(d.fields).toEqual({ sla_hours: { text: 'Must be at most 720.' } })
    expect(d.notice).toEqual({ text: 'Not allowed.' })
  })

  it('404 closes the dialog and reloads', () => {
    expect(describeConfigProblem(p(404, { code: 'NOT_FOUND' }), [])).toMatchObject({ closeDialog: true, reload: true })
  })

  it('503 and 429 start the wait; offline keeps the dialog open', () => {
    expect(describeConfigProblem(p(503, { code: 'SERVICE_UNAVAILABLE', retryable: true }), [])).toMatchObject({
      unavailable: true,
      notice: { key: 'admin.common.errors.unavailable' },
    })
    expect(describeConfigProblem(p(429), [])).toMatchObject({ unavailable: true })
    expect(describeConfigProblem(p(0, { retryable: true }), [])).toMatchObject({
      closeDialog: false,
      notice: { key: 'admin.common.errors.network' },
    })
  })

  it('canRetry: only retryable problems', () => {
    expect(canRetry(p(503, { retryable: true }))).toBe(true)
    expect(canRetry(p(0, { retryable: true }))).toBe(true)
    expect(canRetry(p(403))).toBe(false)
    expect(canRetry(new Error('x'))).toBe(false)
  })

  it('anything else shows the server detail', () => {
    expect(describeConfigProblem(p(403, { detail: 'Managers only.' }), []).notice).toEqual({ text: 'Managers only.' })
    expect(describeConfigProblem(new Error('x'), []).notice).toEqual({ key: 'admin.common.errors.generic' })
  })
})
