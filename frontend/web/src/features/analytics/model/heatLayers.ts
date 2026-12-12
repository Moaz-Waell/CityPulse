import type { CircleLayerSpecification, HeatmapLayerSpecification } from 'maplibre-gl'
import { HEATMAP_RAMP_TOKENS, LAYER_IDS } from '@/shared/map/layers'

/**
 * Heatmap source + layers (R3). Pure: the ramp colours are resolved from `--cp-heat-0..4` by the
 * caller (MapLibre paint cannot read CSS variables), so the expressions are unit-tested.
 */
export const HEAT_SOURCE_ID = LAYER_IDS.heatmap
export const HEAT_LAYER = {
  heat: `${LAYER_IDS.heatmap}-heat`,
  cells: `${LAYER_IDS.heatmap}-cells`,
} as const

/** Above this zoom the heatmap fades into one circle per cell (count on hover). */
export const CELL_MIN_ZOOM = 14
export const HEAT_MAX_ZOOM = 16

export type HeatRamp = readonly [string, string, string, string, string]

export function resolveHeatRamp(resolve: (token: string) => string): HeatRamp {
  return HEATMAP_RAMP_TOKENS.map((token) => resolve(token)) as unknown as HeatRamp
}

/** Density 0 is transparent (no cream tint over the whole map), then the five ramp steps. */
export function heatLayers(
  ramp: HeatRamp,
  maxCount: number,
  surface: string,
): { heat: HeatmapLayerSpecification; cells: CircleLayerSpecification } {
  const top = Math.max(1, maxCount)
  // Circle stops start at 1 open defect, so their top stop must be > 1 (strictly ascending inputs).
  const cellTop = Math.max(2, top)
  return {
    heat: {
      id: HEAT_LAYER.heat,
      type: 'heatmap',
      source: HEAT_SOURCE_ID,
      maxzoom: HEAT_MAX_ZOOM,
      paint: {
        'heatmap-weight': ['interpolate', ['linear'], ['get', 'open_count'], 0, 0, top, 1],
        'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 10, 1, HEAT_MAX_ZOOM, 3],
        'heatmap-color': [
          'interpolate',
          ['linear'],
          ['heatmap-density'],
          0,
          'rgba(0,0,0,0)',
          0.2,
          ramp[0],
          0.4,
          ramp[1],
          0.6,
          ramp[2],
          0.8,
          ramp[3],
          1,
          ramp[4],
        ],
        'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 10, 12, HEAT_MAX_ZOOM, 40],
        'heatmap-opacity': ['interpolate', ['linear'], ['zoom'], CELL_MIN_ZOOM, 0.85, HEAT_MAX_ZOOM, 0],
      },
    },
    cells: {
      id: HEAT_LAYER.cells,
      type: 'circle',
      source: HEAT_SOURCE_ID,
      minzoom: CELL_MIN_ZOOM,
      paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'open_count'], 1, 8, cellTop, 16],
        'circle-color': [
          'interpolate',
          ['linear'],
          ['get', 'open_count'],
          1,
          ramp[1],
          cellTop,
          ramp[4],
        ],
        'circle-stroke-color': surface,
        'circle-stroke-width': 1,
        'circle-opacity': ['interpolate', ['linear'], ['zoom'], CELL_MIN_ZOOM, 0, CELL_MIN_ZOOM + 1, 1],
      },
    },
  }
}
