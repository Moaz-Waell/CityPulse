import 'maplibre-gl/dist/maplibre-gl.css'
import type { ReactNode, Ref } from 'react'
import { useTranslation } from 'react-i18next'
import MapGL, { AttributionControl, type MapProps, type MapRef, NavigationControl } from 'react-map-gl/maplibre'
import { INITIAL_VIEW, mapStyleFor, OSM_ATTRIBUTION } from '@/shared/map/maplibre'
import '@/shared/map/worker'
import { useThemeStore } from '../theme'
import { cn } from './cn'

/** Map props a screen may pass through (all optional; P3-04). Style and attribution stay fixed. */
export type CpMapPassthroughProps = Pick<
  MapProps,
  | 'initialViewState'
  | 'interactiveLayerIds'
  | 'cursor'
  | 'onLoad'
  | 'onMoveEnd'
  | 'onClick'
  | 'onMouseMove'
  | 'onMouseLeave'
>

export interface CpMapContainerProps extends CpMapPassthroughProps {
  /** Layers, markers, popups. */
  children?: ReactNode
  /** Override the style URL (defaults to VITE_MAP_STYLE_URL → OpenFreeMap liberty). */
  styleUrl?: string
  className?: string
  /** Imperative map handle (flyTo, getBounds, getSource). */
  mapRef?: Ref<MapRef>
}

/**
 * MapLibre map centred on Cairo (zoom 11 unless `initialViewState` says otherwise) with OSM
 * attribution always visible (ADR-012).
 */
export function CpMapContainer({ children, styleUrl, className, mapRef, initialViewState, ...events }: CpMapContainerProps) {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  return (
    <div
      role="region"
      aria-label={t('map.label')}
      className={cn('relative h-full w-full overflow-hidden bg-surface-sunken', className)}
      data-testid="cp-map"
    >
      <MapGL
        ref={mapRef}
        initialViewState={initialViewState ?? INITIAL_VIEW}
        mapStyle={styleUrl ?? mapStyleFor(theme)}
        attributionControl={false}
        style={{ width: '100%', height: '100%' }}
        {...events}
      >
        <AttributionControl position="bottom-right" compact={false} customAttribution={OSM_ATTRIBUTION} />
        <NavigationControl position="top-right" showCompass={false} />
        {children}
      </MapGL>
    </div>
  )
}
