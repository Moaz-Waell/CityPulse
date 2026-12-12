import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type ReactNode, useEffect, useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@/shared/map/worker', () => ({}))

/** Latest props of the stub map, so a test can "click" or "load" it (jsdom has no WebGL). */
const mapPropsRef: { current: Record<string, (e: unknown) => void> } = { current: {} }
type Handler = (e: unknown) => void
const fakeMap = {
  handlers: new Map<string, Handler>(),
  dragPan: { disable: vi.fn(), enable: vi.fn() },
  on: vi.fn((type: string, a: string | Handler, b?: Handler) => {
    fakeMap.handlers.set(typeof a === 'string' ? `${type}:${a}` : type, (b ?? a) as Handler)
  }),
  once: vi.fn((type: string, h: Handler) => fakeMap.handlers.set(type, h)),
  off: vi.fn((type: string) => fakeMap.handlers.delete(type)),
  fitBounds: vi.fn(),
}

vi.mock('react-map-gl/maplibre', async () => {
  const { forwardRef, useImperativeHandle } = await import('react')
  return {
    default: forwardRef(function MapStub(props: Record<string, unknown> & { children?: ReactNode }, ref) {
      useImperativeHandle(ref, () => fakeMap)
      useEffect(() => {
        mapPropsRef.current = props as Record<string, (e: unknown) => void>
      })
      const onLoad = props.onLoad as ((e: unknown) => void) | undefined
      useEffect(() => onLoad?.({ target: fakeMap }), []) // eslint-disable-line react-hooks/exhaustive-deps
      return (
        <div data-testid="maplibre" data-view={JSON.stringify(props.initialViewState ?? null)}>
          {props.children}
        </div>
      )
    }),
    AttributionControl: () => null,
    NavigationControl: () => null,
    Source: ({ children, data }: { children: ReactNode; data: unknown }) => (
      <div data-testid="editor-source" data-json={JSON.stringify(data)}>
        {children}
      </div>
    ),
    Layer: () => null,
  }
})

const { CpPolygonEditor, EMPTY_POLYGON, polygonEditorReducer, editorGeoJson, boundsOf } = await import('./CpPolygonEditor')
type Value = Parameters<typeof polygonEditorReducer>[0]

const clickMap = (lng: number, lat: number, features: unknown[] = []) =>
  act(() => mapPropsRef.current.onClick!({ lngLat: { lng, lat }, features }))

function Harness({ initial = EMPTY_POLYGON, crossing = false, message = null }: { initial?: Value; crossing?: boolean; message?: string | null }) {
  const [value, setValue] = useState(initial)
  return (
    <>
      <CpPolygonEditor
        value={value}
        onChange={setValue}
        crossing={crossing}
        message={message}
        parsePaste={(text) => (text.startsWith('[') ? { vertices: JSON.parse(text) as [number, number][] } : { error: 'Bad paste' })}
      />
      <output data-testid="state">{JSON.stringify(value)}</output>
    </>
  )
}
const state = (): Value => JSON.parse(screen.getByTestId('state').textContent ?? '{}') as Value

describe('polygonEditorReducer', () => {
  it('add / move / undo / close / clear / load', () => {
    let s = polygonEditorReducer(EMPTY_POLYGON, { type: 'add', at: [1, 1] })
    s = polygonEditorReducer(s, { type: 'add', at: [2, 1] })
    expect(polygonEditorReducer(s, { type: 'close' })).toBe(s) // fewer than 3
    s = polygonEditorReducer(s, { type: 'add', at: [2, 2] })
    s = polygonEditorReducer(s, { type: 'close' })
    expect(s).toEqual({ vertices: [[1, 1], [2, 1], [2, 2]], closed: true })
    expect(polygonEditorReducer(s, { type: 'add', at: [9, 9] })).toBe(s) // closed: clicks ignored
    s = polygonEditorReducer(s, { type: 'move', index: 1, at: [3, 1] })
    expect(s.vertices[1]).toEqual([3, 1])
    s = polygonEditorReducer(s, { type: 'undo' })
    expect(s).toEqual({ vertices: [[1, 1], [3, 1], [2, 2]], closed: false }) // re-opens first
    s = polygonEditorReducer(s, { type: 'undo' })
    expect(s.vertices).toHaveLength(2)
    expect(polygonEditorReducer(s, { type: 'clear' })).toEqual(EMPTY_POLYGON)
    expect(polygonEditorReducer(EMPTY_POLYGON, { type: 'load', vertices: [[0, 0], [1, 0], [1, 1]] }).closed).toBe(true)
  })

  it('editorGeoJson: fill only when closed, vertices carry their index', () => {
    const open = editorGeoJson({ vertices: [[0, 0], [1, 0], [1, 1]], closed: false })
    expect(open.features.map((f) => f.properties.kind)).toEqual(['line', 'vertex', 'vertex', 'vertex'])
    const closed = editorGeoJson({ vertices: [[0, 0], [1, 0], [1, 1]], closed: true })
    expect(closed.features[0]!.geometry).toEqual({ type: 'Polygon', coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] })
    expect(closed.features[3]!.properties).toEqual({ kind: 'vertex', index: 1 })
  })

  it('boundsOf', () => {
    expect(boundsOf([])).toBeNull()
    expect(boundsOf([[31.2, 30.1], [31.3, 30.0]])).toEqual([31.2, 30.0, 31.3, 30.1])
  })
})

describe('CpPolygonEditor', () => {
  it('click adds vertices; Undo, Close shape and Clear work', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    expect(screen.getByRole('button', { name: 'Close shape' })).toBeDisabled()
    clickMap(31.23, 30.04)
    clickMap(31.24, 30.04)
    clickMap(31.24, 30.05)
    expect(state().vertices).toHaveLength(3)
    expect(screen.getByTestId('polygon-count')).toHaveTextContent('Points: 3')
    await user.click(screen.getByRole('button', { name: 'Undo' }))
    expect(state().vertices).toHaveLength(2)
    clickMap(31.23, 30.05)
    await user.click(screen.getByRole('button', { name: 'Close shape' }))
    expect(state().closed).toBe(true)
    clickMap(31.0, 30.0) // ignored once closed
    expect(state().vertices).toHaveLength(3)
    await user.click(screen.getByRole('button', { name: 'Clear' }))
    expect(state()).toEqual(EMPTY_POLYGON)
  })

  it('clicking a vertex does not add one; clicking the first vertex closes the shape', () => {
    render(<Harness initial={{ vertices: [[0, 0], [1, 0], [1, 1]], closed: false }} />)
    clickMap(1, 0, [{ layer: { id: 'cp-polygon-editor-vertices' }, properties: { index: 1 } }])
    expect(state()).toEqual({ vertices: [[0, 0], [1, 0], [1, 1]], closed: false })
    clickMap(0, 0, [{ layer: { id: 'cp-polygon-editor-vertices' }, properties: { index: 0 } }])
    expect(state().closed).toBe(true)
  })

  it('Backspace undoes the last vertex when focus is inside the editor', async () => {
    const user = userEvent.setup()
    render(<Harness initial={{ vertices: [[0, 0], [1, 0], [1, 1]], closed: false }} />)
    screen.getByRole('button', { name: 'Undo' }).focus()
    await user.keyboard('{Backspace}')
    expect(state().vertices).toEqual([[0, 0], [1, 0]])
  })

  it('drags a vertex with the map listeners and restores pan', () => {
    render(<Harness initial={{ vertices: [[0, 0], [1, 0], [1, 1]], closed: true }} />)
    const down = fakeMap.handlers.get('mousedown:cp-polygon-editor-vertices')!
    act(() => down({ features: [{ properties: { index: 2 } }], preventDefault: vi.fn() }))
    expect(fakeMap.dragPan.disable).toHaveBeenCalled()
    act(() => fakeMap.handlers.get('mousemove')!({ lngLat: { lng: 2, lat: 2 } }))
    expect(state().vertices[2]).toEqual([2, 2])
    act(() => fakeMap.handlers.get('mouseup')!({}))
    expect(fakeMap.dragPan.enable).toHaveBeenCalled()
  })

  it('a drag released outside the map (window mouseup) still ends the drag', () => {
    fakeMap.dragPan.enable.mockClear()
    render(<Harness initial={{ vertices: [[0, 0], [1, 0], [1, 1]], closed: true }} />)
    const down = fakeMap.handlers.get('mousedown:cp-polygon-editor-vertices')!
    act(() => down({ features: [{ properties: { index: 0 } }], preventDefault: vi.fn() }))
    act(() => {
      window.dispatchEvent(new MouseEvent('mouseup'))
    })
    expect(fakeMap.dragPan.enable).toHaveBeenCalledTimes(1)
    expect(fakeMap.off).toHaveBeenCalledWith('mousemove', expect.any(Function))
    // A later map mouseup (the once-listener) is harmless.
    act(() => fakeMap.handlers.get('mouseup')?.({}))
    expect(fakeMap.dragPan.enable).toHaveBeenCalledTimes(1)
  })

  it('fits the initial view to an existing shape', () => {
    render(<Harness initial={{ vertices: [[31.2, 30.0], [31.3, 30.0], [31.3, 30.1]], closed: true }} />)
    expect(JSON.parse(screen.getByTestId('maplibre').dataset.view ?? 'null')).toMatchObject({ bounds: [31.2, 30.0, 31.3, 30.1] })
  })

  it('Paste GeoJSON: shows the parse error, then loads the shape', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(screen.getByRole('button', { name: 'Paste GeoJSON' }))
    const box = screen.getByLabelText('GeoJSON (Polygon or Feature)')
    await user.type(box, 'nope')
    await user.click(screen.getByRole('button', { name: 'Use this shape' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Bad paste')
    await user.clear(box)
    await user.click(box)
    await user.paste('[[0,0],[1,0],[1,1]]')
    await user.click(screen.getByRole('button', { name: 'Use this shape' }))
    expect(state()).toEqual({ vertices: [[0, 0], [1, 0], [1, 1]], closed: true })
    expect(fakeMap.fitBounds).toHaveBeenCalled()
  })

  it('shows the crossing message as a warning', () => {
    render(<Harness crossing message="The edges cross. Move a point." />)
    const msg = screen.getByTestId('polygon-message')
    expect(msg).toHaveTextContent('The edges cross. Move a point.')
    expect(msg).toHaveClass('text-warning')
  })

  it('renders right-to-left with its help text and controls', () => {
    render(
      <div dir="rtl">
        <Harness />
      </div>,
    )
    const group = screen.getByRole('group', { name: 'Zone boundary editor' })
    expect(group.closest('[dir="rtl"]')).not.toBeNull()
    expect(group).toHaveAccessibleDescription(/Backspace removes the last point/)
    expect(screen.getByTestId('polygon-count')).toHaveClass('ms-auto')
  })
})
