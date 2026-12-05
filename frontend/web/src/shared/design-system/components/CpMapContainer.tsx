import 'maplibre-gl/dist/maplibre-gl.css'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import MapGL, { AttributionControl, NavigationControl } from 'react-map-gl/maplibre'
import { INITIAL_VIEW, mapStyleFor, OSM_ATTRIBUTION } from '@/shared/map/maplibre'
import '@/shared/map/worker'
import { useThemeStore } from '../theme'
import { cn } from './cn'

export interface CpMapContainerProps {
  /** Layers, markers, popups. */
  children?: ReactNode
  /** Override the style URL (defaults to VITE_MAP_STYLE_URL → OpenFreeMap liberty). */
  styleUrl?: string
  className?: string
}

/** MapLibre map centred on Cairo (zoom 11) with OSM attribution always visible (ADR-012). */
export function CpMapContainer({ children, styleUrl, className }: CpMapContainerProps) {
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
        initialViewState={INITIAL_VIEW}
        mapStyle={styleUrl ?? mapStyleFor(theme)}
        attributionControl={false}
        style={{ width: '100%', height: '100%' }}
      >
        <AttributionControl position="bottom-right" compact={false} customAttribution={OSM_ATTRIBUTION} />
        <NavigationControl position="top-right" showCompass={false} />
        {children}
      </MapGL>
    </div>
  )
}
