import { ArrowCounterClockwise, ClipboardText, Polygon as PolygonIcon, Trash } from '@phosphor-icons/react'
import type { Feature, FeatureCollection, LineString, Point, Polygon } from 'geojson'
import type { Map as MapLibreMap, MapLayerMouseEvent as MapLibreLayerMouseEvent, MapMouseEvent } from 'maplibre-gl'
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Layer, type MapLayerMouseEvent, type MapRef, Source } from 'react-map-gl/maplibre'
import { resolveTokenColor } from '@/shared/map/layers'
import { useThemeStore } from '../theme'
import { CpButton } from './CpButton'
import { CpMapContainer } from './CpMapContainer'
import { cn } from './cn'

/** GeoJSON position `[lng, lat]`. */
export type EditorLngLat = [number, number]

export interface PolygonEditorValue {
  /** Open list of vertices (the ring is closed when the body is built). */
  vertices: EditorLngLat[]
  /** "Close shape" pressed (or a shape loaded/pasted): clicks no longer add vertices. */
  closed: boolean
}

export type PolygonEditorAction =
  | { type: 'add'; at: EditorLngLat }
  | { type: 'move'; index: number; at: EditorLngLat }
  | { type: 'undo' }
  | { type: 'close' }
  | { type: 'clear' }
  | { type: 'load'; vertices: EditorLngLat[] }

export const EMPTY_POLYGON: PolygonEditorValue = { vertices: [], closed: false }
/** A ring needs 3 distinct vertices (4 positions with the closing one). */
export const POLYGON_MIN_VERTICES = 3

/**
 * Pure editor state (tested without WebGL). Undo on a closed shape re-opens it first; a click
 * on a closed shape does nothing (drag a vertex to change it, or Clear).
 */
export function polygonEditorReducer(state: PolygonEditorValue, action: PolygonEditorAction): PolygonEditorValue {
  switch (action.type) {
    case 'add':
      return state.closed ? state : { vertices: [...state.vertices, action.at], closed: false }
    case 'move':
      if (action.index < 0 || action.index >= state.vertices.length) return state
      return { ...state, vertices: state.vertices.map((v, i) => (i === action.index ? action.at : v)) }
    case 'undo':
      if (state.closed) return { ...state, closed: false }
      return state.vertices.length === 0 ? state : { vertices: state.vertices.slice(0, -1), closed: false }
    case 'close':
      return state.vertices.length >= POLYGON_MIN_VERTICES ? { ...state, closed: true } : state
    case 'clear':
      return EMPTY_POLYGON
    case 'load':
      return { vertices: action.vertices, closed: action.vertices.length >= POLYGON_MIN_VERTICES }
  }
}

/** `[minLng, minLat, maxLng, maxLat]` of some positions, or null when there are none. */
export function boundsOf(points: readonly EditorLngLat[]): [number, number, number, number] | null {
  if (points.length === 0) return null
  let [minLng, minLat] = points[0]!
  let [maxLng, maxLat] = points[0]!
  for (const [lng, lat] of points) {
    minLng = Math.min(minLng, lng)
    maxLng = Math.max(maxLng, lng)
    minLat = Math.min(minLat, lat)
    maxLat = Math.max(maxLat, lat)
  }
  return [minLng, minLat, maxLng, maxLat]
}

export const POLYGON_EDITOR_LAYER = {
  fill: 'cp-polygon-editor-fill',
  line: 'cp-polygon-editor-line',
  vertices: 'cp-polygon-editor-vertices',
} as const
const SOURCE_ID = 'cp-polygon-editor'

type EditorFeature = Feature<Polygon | LineString | Point, { kind: 'fill' | 'line' | 'vertex'; index?: number }>

export function editorGeoJson({ vertices, closed }: PolygonEditorValue): FeatureCollection<
  Polygon | LineString | Point,
  { kind: 'fill' | 'line' | 'vertex'; index?: number }
> {
  const features: EditorFeature[] = []
  if (closed && vertices.length >= POLYGON_MIN_VERTICES) {
    features.push({
      type: 'Feature',
      geometry: { type: 'Polygon', coordinates: [[...vertices, vertices[0]!]] },
      properties: { kind: 'fill' },
    })
  }
  if (vertices.length >= 2) {
    const line = closed ? [...vertices, vertices[0]!] : vertices
    features.push({ type: 'Feature', geometry: { type: 'LineString', coordinates: line }, properties: { kind: 'line' } })
  }
  vertices.forEach((v, index) =>
    features.push({ type: 'Feature', geometry: { type: 'Point', coordinates: v }, properties: { kind: 'vertex', index } }),
  )
  return { type: 'FeatureCollection', features }
}

export type PasteParse = { vertices: EditorLngLat[] } | { error: string }

export interface CpPolygonEditorProps {
  value: PolygonEditorValue
  onChange: (next: PolygonEditorValue) => void
  /** The edges cross: outline in `warning` (the caller runs the check; `shared` has no rules). */
  crossing?: boolean
  /** One message under the map (crossing warning, server `INVALID_GEOMETRY` …). */
  message?: string | null
  /** Parses the "Paste GeoJSON" text into vertices, or returns a message. */
  parsePaste: (text: string) => PasteParse
  className?: string
}

/**
 * Zone boundary editor (DESIGN_SYSTEM §6, no draw plugin): click adds a vertex, drag moves one,
 * Undo (also Backspace), Close shape, Clear, and "Paste GeoJSON" as the keyboard alternative.
 * Vertex handles 12 px `primary` circles; outline 2 px `primary`; fill `primary` at 12 %;
 * outline `warning` when the edges cross.
 */
export function CpPolygonEditor({ value, onChange, crossing = false, message, parsePaste, className }: CpPolygonEditorProps) {
  const { t } = useTranslation()
  const helpId = useId()
  const messageId = useId()
  const pasteId = useId()
  const mapRef = useRef<MapRef | null>(null)
  const latest = useRef({ value, onChange })
  useLayoutEffect(() => {
    latest.current = { value, onChange }
  })
  const detach = useRef<(() => void) | null>(null)
  const [pasteOpen, setPasteOpen] = useState(false)
  const [pasteText, setPasteText] = useState('')
  const [pasteError, setPasteError] = useState<string | null>(null)
  const theme = useThemeStore((s) => s.theme)

  // MapLibre paint cannot read CSS variables: resolve the tokens when the theme changes.
  const colors = useMemo(
    () => ({
      primary: resolveTokenColor('--cp-primary'),
      warning: resolveTokenColor('--cp-warning'),
      surface: resolveTokenColor('--cp-surface'),
    }),
    [theme], // eslint-disable-line react-hooks/exhaustive-deps
  )
  const stroke = crossing ? colors.warning : colors.primary
  const data = useMemo(() => editorGeoJson(value), [value])
  // Fit the shape once, when the editor opens (later edits keep the user's view).
  const [initialView] = useState(() => {
    const b = boundsOf(value.vertices)
    return b ? { bounds: b, fitBoundsOptions: { padding: 48, maxZoom: 17 } } : undefined
  })

  const dispatch = (action: PolygonEditorAction) => {
    const { value: current, onChange: emit } = latest.current
    const next = polygonEditorReducer(current, action)
    if (next !== current) emit(next)
  }

  useEffect(() => () => detach.current?.(), [])

  /** Vertex drag: imperative listeners (CpMapContainer passes no mousedown/up props). */
  const onLoad = (e: { target: MapLibreMap }) => {
    const map = e.target
    const onDown = (down: MapLibreLayerMouseEvent) => {
      const index = down.features?.[0]?.properties?.index
      if (typeof index !== 'number') return
      down.preventDefault()
      map.dragPan.disable()
      const onMove = (move: MapMouseEvent) => dispatch({ type: 'move', index, at: [move.lngLat.lng, move.lngLat.lat] })
      let done = false
      // Released over the map (`mouseup`) or outside it (window): whichever comes first ends the drag.
      const onUp = () => {
        if (done) return
        done = true
        map.off('mousemove', onMove)
        map.off('mouseup', onUp)
        window.removeEventListener('mouseup', onUp)
        map.dragPan.enable()
      }
      map.on('mousemove', onMove)
      map.once('mouseup', onUp)
      window.addEventListener('mouseup', onUp)
    }
    map.on('mousedown', POLYGON_EDITOR_LAYER.vertices, onDown)
    detach.current = () => map.off('mousedown', POLYGON_EDITOR_LAYER.vertices, onDown)
  }

  const onClick = (e: MapLayerMouseEvent) => {
    const hit = e.features?.find((f) => f.layer?.id === POLYGON_EDITOR_LAYER.vertices)
    if (hit) {
      // Clicking the first vertex closes the shape.
      if (hit.properties?.index === 0) dispatch({ type: 'close' })
      return
    }
    dispatch({ type: 'add', at: [e.lngLat.lng, e.lngLat.lat] })
  }

  // Backspace = undo while focus is inside the editor (a control or the map canvas), never while
  // typing in a field. A native listener: the group itself is not an interactive element.
  const groupRef = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    const el = groupRef.current
    if (!el) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Backspace') return
      const tag = (e.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      e.preventDefault()
      const { value: current, onChange: emit } = latest.current
      const next = polygonEditorReducer(current, { type: 'undo' })
      if (next !== current) emit(next)
    }
    el.addEventListener('keydown', onKeyDown)
    return () => el.removeEventListener('keydown', onKeyDown)
  }, [])

  const applyPaste = () => {
    const parsed = parsePaste(pasteText)
    if ('error' in parsed) {
      setPasteError(parsed.error)
      return
    }
    setPasteError(null)
    setPasteOpen(false)
    setPasteText('')
    dispatch({ type: 'load', vertices: parsed.vertices })
    const b = boundsOf(parsed.vertices)
    if (b) mapRef.current?.fitBounds(b, { padding: 48, maxZoom: 17, duration: 0 })
  }

  const count = value.vertices.length
  return (
    <div className={cn('flex flex-col gap-2', className)} data-testid="cp-polygon-editor">
      <div
        ref={groupRef}
        role="group"
        aria-label={t('admin.zones.editor.label')}
        aria-describedby={`${helpId}${message ? ` ${messageId}` : ''}`}
        className="flex flex-col gap-2"
      >
        <div className="flex flex-wrap items-center gap-2">
          <CpButton
            size="dense"
            variant="secondary"
            icon={ArrowCounterClockwise}
            disabled={count === 0}
            onClick={() => dispatch({ type: 'undo' })}
          >
            {t('admin.zones.editor.undo')}
          </CpButton>
          <CpButton
            size="dense"
            variant="secondary"
            icon={PolygonIcon}
            disabled={value.closed || count < POLYGON_MIN_VERTICES}
            onClick={() => dispatch({ type: 'close' })}
          >
            {t('admin.zones.editor.close')}
          </CpButton>
          <CpButton size="dense" variant="ghost" icon={Trash} disabled={count === 0} onClick={() => dispatch({ type: 'clear' })}>
            {t('admin.zones.editor.clear')}
          </CpButton>
          <CpButton
            size="dense"
            variant="ghost"
            icon={ClipboardText}
            aria-expanded={pasteOpen}
            aria-controls={pasteId}
            onClick={() => setPasteOpen((o) => !o)}
          >
            {t('admin.zones.editor.paste')}
          </CpButton>
          <span className="ms-auto text-caption text-text-muted tnum" aria-live="polite" data-testid="polygon-count">
            {t('admin.zones.editor.points', { count })}
          </span>
        </div>
        <p id={helpId} className="text-caption text-text-muted">
          {t('admin.zones.editor.help')}
        </p>
        <div className="aspect-video w-full overflow-hidden rounded-md border border-border">
          <CpMapContainer
            mapRef={mapRef}
            initialViewState={initialView}
            interactiveLayerIds={[POLYGON_EDITOR_LAYER.vertices]}
            cursor="crosshair"
            onLoad={onLoad}
            onClick={onClick}
          >
            <Source id={SOURCE_ID} type="geojson" data={data}>
              <Layer
                id={POLYGON_EDITOR_LAYER.fill}
                type="fill"
                filter={['==', ['get', 'kind'], 'fill']}
                paint={{ 'fill-color': stroke, 'fill-opacity': 0.12 }}
              />
              <Layer
                id={POLYGON_EDITOR_LAYER.line}
                type="line"
                filter={['==', ['get', 'kind'], 'line']}
                paint={{ 'line-color': stroke, 'line-width': 2 }}
              />
              <Layer
                id={POLYGON_EDITOR_LAYER.vertices}
                type="circle"
                filter={['==', ['get', 'kind'], 'vertex']}
                paint={{ 'circle-radius': 6, 'circle-color': stroke, 'circle-stroke-color': colors.surface, 'circle-stroke-width': 2 }}
              />
            </Source>
          </CpMapContainer>
        </div>
      </div>
      {message ? (
        <p id={messageId} role="alert" data-testid="polygon-message" className={cn('text-body', crossing ? 'text-warning' : 'text-danger')}>
          {message}
        </p>
      ) : null}
      {pasteOpen ? (
        <div id={pasteId} className="flex flex-col gap-2">
          <label htmlFor={`${pasteId}-text`} className="text-label text-text">
            {t('admin.zones.editor.pasteLabel')}
          </label>
          <textarea
            id={`${pasteId}-text`}
            rows={4}
            value={pasteText}
            onChange={(e) => setPasteText(e.target.value)}
            aria-invalid={pasteError ? true : undefined}
            className="w-full rounded-sm border border-border-strong bg-surface p-2 font-mono text-mono text-text"
          />
          {pasteError ? (
            <p role="alert" className="text-caption text-danger">
              {pasteError}
            </p>
          ) : null}
          <div>
            <CpButton size="dense" variant="secondary" disabled={!pasteText.trim()} onClick={applyPaste}>
              {t('admin.zones.editor.pasteApply')}
            </CpButton>
          </div>
        </div>
      ) : null}
    </div>
  )
}
