import { forwardRef, type ReactNode, useEffect, useId, useImperativeHandle } from 'react'
import { vi } from 'vitest'

/**
 * `react-map-gl/maplibre` stand-in for jsdom (no WebGL). Each map registers its latest props by
 * DOM id so a test can click the map inside a dialog: `clickMap(el, lng, lat)`.
 * Use with `vi.mock('react-map-gl/maplibre', () => import('<path>/mapStub'))`.
 */
type Props = Record<string, unknown> & { children?: ReactNode }
const registry = new Map<string, Props>()

export const fakeMap = {
  fitBounds: vi.fn(),
  dragPan: { disable: vi.fn(), enable: vi.fn() },
  on: vi.fn(),
  once: vi.fn(),
  off: vi.fn(),
}

export function clickMap(el: HTMLElement, lng: number, lat: number, features: unknown[] = []) {
  const props = registry.get(el.dataset.mapId ?? '')
  const onClick = props?.onClick as ((e: unknown) => void) | undefined
  onClick?.({ lngLat: { lng, lat }, features })
}

const MapStub = forwardRef(function MapStub(props: Props, ref) {
  const id = useId()
  useImperativeHandle(ref, () => fakeMap)
  useEffect(() => {
    registry.set(id, props)
  })
  useEffect(() => {
    const onLoad = props.onLoad as ((e: unknown) => void) | undefined
    onLoad?.({ target: fakeMap })
    return () => void registry.delete(id)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div data-testid="maplibre" data-map-id={id}>
      {props.children}
    </div>
  )
})

export default MapStub
export const AttributionControl = () => null
export const NavigationControl = () => null
export const Popup = () => null
export const Source = ({ id, data, children }: { id: string; data: unknown; children?: ReactNode }) => (
  <div data-testid={`source-${id}`} data-json={JSON.stringify(data)}>
    {children}
  </div>
)
export const Layer = ({ id, filter }: { id: string; filter?: unknown }) => (
  <div data-testid={`layer-${id}`} data-filter={JSON.stringify(filter ?? null)} />
)
