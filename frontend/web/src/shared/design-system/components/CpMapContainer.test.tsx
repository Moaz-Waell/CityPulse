import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { DEFAULT_MAP_STYLE_URL, OSM_ATTRIBUTION } from '@/shared/map/maplibre'

vi.mock('@/shared/map/worker', () => ({}))
// jsdom has no WebGL: replace the MapLibre React bindings with inspectable stubs.
vi.mock('react-map-gl/maplibre', () => ({
  default: ({ children, mapStyle, initialViewState }: { children: ReactNode; mapStyle: string; initialViewState: object }) => (
    <div data-testid="maplibre" data-style={mapStyle} data-view={JSON.stringify(initialViewState)}>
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
})
