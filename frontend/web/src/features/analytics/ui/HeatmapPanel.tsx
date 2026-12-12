import type { Point } from 'geojson'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Layer, type MapLayerMouseEvent, type MapRef, Popup, Source } from 'react-map-gl/maplibre'
import { categoryLabel } from '@/entities/ticket'
import { CpMapContainer, CpSkeleton, useThemeStore } from '@/shared/design-system'
import { HEATMAP_RAMP_TOKENS, resolveTokenColor } from '@/shared/map/layers'
import type { Category, Window } from '../api/analyticsApi'
import { useHeatmap } from '../api/queries'
import { type Bounds, type MapMode, type Period, toBbox } from '../model/filters'
import { HEAT_LAYER, HEAT_SOURCE_ID, heatLayers, resolveHeatRamp } from '../model/heatLayers'
import { topCells } from '../model/mappers'
import { Panel, QueryBody } from './Panel'
import { Segmented } from './Segmented'

/** `moveend` → bbox is debounced by 400 ms (R3). */
export const BBOX_DEBOUNCE_MS = 400

interface Hover {
  lng: number
  lat: number
  count: number
}

function readBounds(map: MapRef): Bounds {
  const b = map.getBounds()
  return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]
}

function Legend() {
  const { t } = useTranslation()
  return (
    <div className="flex items-center gap-2 text-caption text-text-muted" role="img" aria-label={t('analytics.heatmap.legendLabel')}>
      <span aria-hidden>{t('analytics.heatmap.fewer')}</span>
      <span aria-hidden className="flex overflow-hidden rounded-xs border border-border" data-testid="heat-legend">
        {HEATMAP_RAMP_TOKENS.map((token) => (
          <span key={token} className="h-2 w-6" style={{ backgroundColor: `var(${token})` }} />
        ))}
      </span>
      <span aria-hidden>{t('analytics.heatmap.more')}</span>
    </div>
  )
}

/**
 * Open-defects heatmap (R3): MapLibre heatmap weighted by `open_count`, `--cp-heat-0..4` ramp
 * (never red), one circle per cell at high zoom with the count on hover. "Open now" reads the
 * view; the period mode sends `from`/`to` (live). The visible bounds go out as `bbox`.
 */
export function HeatmapPanel({
  mode,
  onModeChange,
  period,
  window,
  categoryId,
  onCategoryChange,
  categories,
  className,
}: {
  mode: MapMode
  onModeChange: (mode: MapMode) => void
  period: Period
  window: Window
  categoryId: number | null
  onCategoryChange: (categoryId: number | null) => void
  categories: readonly Category[] | undefined
  className?: string
}) {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  const mapRef = useRef<MapRef | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [bbox, setBbox] = useState<string | null>(null)
  const [hover, setHover] = useState<Hover | null>(null)

  const query = useHeatmap({ window: mode === 'period' ? window : null, categoryId, bbox })
  const data = query.data
  const maxCount = useMemo(() => Math.max(0, ...(data?.features.map((f) => f.properties.open_count) ?? [])), [data])
  // Resolved after the theme attribute is applied (tokens.css switches on data-theme).
  const layers = useMemo(
    () => heatLayers(resolveHeatRamp((token) => resolveTokenColor(token)), maxCount, resolveTokenColor('--cp-surface')),
    [maxCount, theme], // eslint-disable-line react-hooks/exhaustive-deps
  )
  const top = useMemo(() => (data ? topCells(data) : []), [data])

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current)
  }, [])

  const emitBounds = () => {
    const map = mapRef.current
    if (map) setBbox(toBbox(readBounds(map)))
  }
  const onMoveEnd = () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(emitBounds, BBOX_DEBOUNCE_MS)
  }
  const onMouseMove = (e: MapLayerMouseEvent) => {
    const feature = e.features?.find((f) => f.layer.id === HEAT_LAYER.cells)
    if (!feature) {
      setHover(null)
      return
    }
    const [lng, lat] = (feature.geometry as Point).coordinates as [number, number]
    const count = Number(feature.properties?.open_count ?? 0)
    setHover((h) => (h && h.lng === lng && h.lat === lat ? h : { lng, lat, count }))
  }

  const sortedCategories = useMemo(
    () => [...(categories ?? [])].sort((a, b) => a.sort_order - b.sort_order || a.id - b.id),
    [categories],
  )

  return (
    <Panel
      title={t('analytics.heatmap.title')}
      testId="heatmap"
      className={className}
      controls={
        <>
          <Segmented
            label={t('analytics.heatmap.modeLabel')}
            options={[
              { value: 'now' as MapMode, label: t('analytics.heatmap.now') },
              { value: 'period' as MapMode, label: t('analytics.heatmap.period', { count: period }) },
            ]}
            value={mode}
            onChange={onModeChange}
            testId="map-mode"
          />
          <label className="inline-flex items-center gap-2 text-label text-text-muted">
            {t('analytics.heatmap.category')}
            <select
              value={categoryId ?? ''}
              onChange={(e) => onCategoryChange(e.target.value === '' ? null : Number(e.target.value))}
              className="h-8 rounded-sm border border-border-strong bg-surface px-2 text-body text-text"
            >
              <option value="">{t('analytics.heatmap.allCategories')}</option>
              {sortedCategories.map((c) => (
                <option key={c.id} value={c.id}>
                  {categoryLabel((key) => t(key), categories, c.id)}
                </option>
              ))}
            </select>
          </label>
        </>
      }
    >
      {/* Height from the panel width (the theme has only token spacing steps, no h-96). */}
      <div className="relative aspect-video w-full overflow-hidden rounded-sm border border-border">
        <CpMapContainer
          mapRef={mapRef}
          interactiveLayerIds={[HEAT_LAYER.cells]}
          cursor={hover ? 'pointer' : undefined}
          onLoad={emitBounds}
          onMoveEnd={onMoveEnd}
          onMouseMove={onMouseMove}
          onMouseLeave={() => setHover(null)}
        >
          <Source id={HEAT_SOURCE_ID} type="geojson" data={data ?? { type: 'FeatureCollection', features: [] }}>
            <Layer {...layers.heat} />
            <Layer {...layers.cells} />
          </Source>
          {hover ? (
            <Popup longitude={hover.lng} latitude={hover.lat} anchor="bottom" offset={12} closeButton={false} closeOnClick={false}>
              <span className="text-caption text-text tnum" data-testid="cell-tooltip">
                {t('analytics.heatmap.tooltip', { count: hover.count })}
              </span>
            </Popup>
          ) : null}
        </CpMapContainer>
      </div>
      <QueryBody query={query} skeleton={<CpSkeleton className="h-4 w-1/3" />}>
        {(heatmap) => (
          <div className="flex flex-wrap items-center justify-between gap-3" data-source={heatmap.source}>
            <Legend />
            {heatmap.features.length === 0 ? (
              <p className="text-caption text-text-muted" role="status">
                {t('analytics.heatmap.empty')} · {t('analytics.heatmap.emptyHelp')}
              </p>
            ) : null}
            {heatmap.truncated ? (
              <p className="text-caption text-text-muted" data-testid="heat-truncated">
                {t('analytics.heatmap.truncated')}
              </p>
            ) : null}
            <ul className="sr-only" aria-label={t('analytics.heatmap.srTop')}>
              {top.map((c) => (
                <li key={`${c.lng},${c.lat}`}>
                  {t('analytics.heatmap.srCell', { count: c.count, lat: c.lat.toFixed(3), lng: c.lng.toFixed(3) })}
                </li>
              ))}
            </ul>
          </div>
        )}
      </QueryBody>
    </Panel>
  )
}
