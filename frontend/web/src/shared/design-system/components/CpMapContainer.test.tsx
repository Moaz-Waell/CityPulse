import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { DEFAULT_MAP_STYLE_URL, OSM_ATTRIBUTION } from '@/shared/map/maplibre'

vi.mock('@/shared/map/worker', () => ({}))
// jsdom has no WebGL: replace the MapLibre React bindings with inspectable stubs.
vi.mock('react-map-gl/maplibre', () => ({
  default: ({
    children,
    mapStyle,
    initialViewState,
    interactiveLayerIds,
    onMoveEnd,
  }: {
    children: ReactNode
    mapStyle: string
    initialViewState: object
    interactiveLayerIds?: string[]
    onMoveEnd?: () => void
  }) => (
    <div
      data-testid="maplibre"
      data-style={mapStyle}
      data-view={JSON.stringify(initialViewState)}
      data-layers={interactiveLayerIds?.join(',')}
      data-has-moveend={String(typeof onMoveEnd === 'function')}
    >
      {children}
    </div>
  ),
  AttributionControl: ({ customAttribution, compact }: { customAttribution: string; compact: boolean }) => (
    <div data-testid="attribution" data-compact={String(compact)}>
      {customAttribution}
    </div>
  ),
  NavigationControl: () => <div data-testid="nav-control" />,
}))

const { CpMapContainer } = await import('./CpMapContainer')

describe('CpMapContainer', () => {
  it('centres on Cairo at zoom 11 with the OpenFreeMap style', () => {
    render(<CpMapContainer />)
    const map = screen.getByTestId('maplibre')
    expect(map).toHaveAttribute('data-style', DEFAULT_MAP_STYLE_URL)
    expect(JSON.parse(map.dataset.view ?? '{}')).toEqual({ latitude: 30.0444, longitude: 31.2357, zoom: 11 })
  })

  it('always shows the OSM attribution, expanded', () => {
    render(<CpMapContainer />)
    expect(screen.getByTestId('attribution')).toHaveTextContent(OSM_ATTRIBUTION)
    expect(screen.getByTestId('attribution')).toHaveAttribute('data-compact', 'false')
  })

  it('is a labelled region and accepts a style override', () => {
    render(<CpMapContainer styleUrl="https://example.test/style.json" />)
    expect(screen.getByRole('region', { name: 'Map of Cairo' })).toBeInTheDocument()
    expect(screen.getByTestId('maplibre')).toHaveAttribute('data-style', 'https://example.test/style.json')
  })

  it('existing callers (no passthrough props) render exactly as before', () => {
    render(<CpMapContainer />)
    const map = screen.getByTestId('maplibre')
    expect(map).not.toHaveAttribute('data-layers')
    expect(map).toHaveAttribute('data-has-moveend', 'false')
  })

  it('passes the view, interactive layers and event handlers through', () => {
    render(
      <CpMapContainer
        initialViewState={{ latitude: 30.05, longitude: 31.24, zoom: 13 }}
        interactiveLayerIds={['a', 'b']}
        onMoveEnd={() => undefined}
      />,
    )
    const map = screen.getByTestId('maplibre')
    expect(JSON.parse(map.dataset.view ?? '{}')).toEqual({ latitude: 30.05, longitude: 31.24, zoom: 13 })
    expect(map).toHaveAttribute('data-layers', 'a,b')
    expect(map).toHaveAttribute('data-has-moveend', 'true')
  })
})
