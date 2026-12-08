import type { FeatureCollection, LineString } from 'geojson'
import { useEffect, useMemo, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Layer, type LineLayerSpecification, type MapRef, Marker, Source } from 'react-map-gl/maplibre'
import { useStore } from 'zustand'
import { BRANCH_STYLES, type BranchKey, cn, CpMapContainer, useThemeStore } from '@/shared/design-system'
import { resolveTokenColor } from '@/shared/map/layers'
import { secondsSince } from '../model/labels'
import { type LiveAlert, queueOf } from '../model/store'
import type { EmergencyLive } from '../model/useEmergencyLive'
import { useNow } from '../model/useNow'
import './emergencyLive.css'

export const TRACK_SOURCE_ID = 'emergency-track'
export const TRACK_LAYER_ID = 'emergency-track-line'

export interface AlertMapProps {
  live: EmergencyLive
  selectedId: string | null
  onOpen: (id: string) => void
  follow: boolean
  onFollowChange: (follow: boolean) => void
}

function trackGeoJson(alert: LiveAlert | undefined): FeatureCollection<LineString> {
  if (!alert || alert.track.length < 2) return { type: 'FeatureCollection', features: [] }
  return {
    type: 'FeatureCollection',
    features: [{ type: 'Feature', properties: { id: alert.view.id }, geometry: { type: 'LineString', coordinates: alert.track } }],
  }
}

const position = (a: LiveAlert) => ({
  lat: a.lastPosition?.lat ?? a.view.location.lat,
  lng: a.lastPosition?.lng ?? a.view.location.lng,
})

/**
 * Live emergency map (R4): one DOM marker per live alert (red circle + branch glyph; RECEIVED
 * pulses; signal lost = grey + dashed amber ring + "Signal lost · N s"), the selected alert's
 * track as a line, and a follow-selected toggle. Reuses `CpMapContainer` (OSM attribution).
 */
export function AlertMap({ live, selectedId, onOpen, follow, onFollowChange }: AlertMapProps) {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  const alerts = useStore(live.store, (s) => s.alerts)
  const now = useNow()
  const mapRef = useRef<MapRef | null>(null)
  const markers = useMemo(() => queueOf(alerts, now).filter((a) => a.finalAt === null), [alerts, now])
  const selected = selectedId ? alerts[selectedId] : undefined
  const track = useMemo(() => trackGeoJson(selected), [selected])
  // MapLibre paint cannot read CSS variables: resolve the token when the theme changes.
  const lineColor = useMemo(() => resolveTokenColor('--cp-emergency'), [theme]) // eslint-disable-line react-hooks/exhaustive-deps
  const lineLayer: LineLayerSpecification = {
    id: TRACK_LAYER_ID,
    type: 'line',
    source: TRACK_SOURCE_ID,
    paint: { 'line-color': lineColor, 'line-width': 3, 'line-opacity': 0.85 },
    layout: { 'line-cap': 'round', 'line-join': 'round' },
  }

  const followTarget = selected && follow ? position(selected) : null
  useEffect(() => {
    if (followTarget) mapRef.current?.easeTo({ center: [followTarget.lng, followTarget.lat], duration: 300 })
  }, [followTarget?.lat, followTarget?.lng]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="relative h-full w-full">
      <CpMapContainer mapRef={mapRef}>
        <Source id={TRACK_SOURCE_ID} type="geojson" data={track}>
          <Layer {...lineLayer} />
        </Source>
        {markers.map((alert) => {
          const { lat, lng } = position(alert)
          const branch = alert.view.branch as BranchKey
          const Glyph = BRANCH_STYLES[branch]?.icon ?? BRANCH_STYLES.UNCLASSIFIED.icon
          const lostS = alert.signalLostSince ? secondsSince(alert.signalLostSince, now) : 0
          return (
            <Marker key={alert.view.id} longitude={lng} latitude={lat} anchor="top">
              <div className="flex flex-col items-center">
                <button
                  type="button"
                  className={cn(
                    'cp-sos-marker',
                    alert.view.status === 'RECEIVED' && !alert.signalLost && 'cp-pulse-ring animate-cp-pulse',
                  )}
                  data-testid="sos-marker"
                  data-alert-id={alert.view.id}
                  data-selected={alert.view.id === selectedId}
                  data-signal-lost={alert.signalLost}
                  aria-label={t('dispatcher.map.marker', {
                    branch: t(`branch.${branch}`),
                    status: t(`status.emergency.${alert.view.status}`),
                  })}
                  onClick={(e) => {
                    e.stopPropagation()
                    onOpen(alert.view.id)
                  }}
                >
                  <Glyph size={14} weight="fill" aria-hidden />
                </button>
                {alert.signalLost ? (
                  <span className="cp-sos-signal-label tnum" data-testid="signal-lost-label">
                    {t('dispatcher.map.signalLost', { seconds: lostS })}
                  </span>
                ) : null}
              </div>
            </Marker>
          )
        })}
      </CpMapContainer>
      <label className="absolute start-3 top-3 z-20 flex items-center gap-2 rounded-sm border border-border bg-surface-raised px-3 py-1 text-label text-text shadow-e2">
        <input
          type="checkbox"
          checked={follow}
          onChange={(e) => onFollowChange(e.target.checked)}
          data-testid="follow-toggle"
          disabled={!selectedId}
        />
        {t('dispatcher.map.follow')}
      </label>
    </div>
  )
}
