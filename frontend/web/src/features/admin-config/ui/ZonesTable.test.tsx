import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { INVALID_GEOMETRY, problemBody, zones } from '../test/fixtures'
import { bodyOf, calls, json, lastToast, mockFetch, renderWithClient, resetAll, signInManager } from '../test/render'

vi.mock('@/shared/map/worker', () => ({}))
vi.mock('react-map-gl/maplibre', () => import('../test/mapStub'))

const { clickMap, fakeMap } = await import('../test/mapStub')
const { ZonesTable } = await import('./ZonesTable')

const URL = '/api/civic/zones'

beforeEach(signInManager)
afterEach(() => {
  resetAll()
  fakeMap.fitBounds.mockReset()
})

function setup(write?: (url: string, init: RequestInit | undefined) => Response | undefined) {
  const fetchMock = mockFetch((url, init) => {
    if ((init?.method ?? 'GET') === 'GET' && url === URL) return json(zones)
    return write?.(url, init)
  })
  renderWithClient(<ZonesTable />)
  return fetchMock
}
const dialog = () => screen.getByRole('dialog')
const editorMap = () => within(dialog()).getByTestId('maplibre')
const click = (lng: number, lat: number) => act(() => clickMap(editorMap(), lng, lat))

/** Five points around Tahrir Square (AC3), with more than 6 decimals to check the rounding. */
const TAHRIR: [number, number][] = [
  [31.2335001234, 30.0455],
  [31.2368, 30.0462],
  [31.2381, 30.0438],
  [31.2357, 30.0420],
  [31.2329, 30.0434],
]

async function openNew(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole('cell', { name: 'Downtown' })
  await user.click(screen.getByRole('button', { name: 'New zone' }))
}

describe('ZonesTable (R4)', () => {
  it('lists zones with an overview map: active solid, inactive dashed; Show on map fits the zone', async () => {
    const user = userEvent.setup()
    setup()
    expect(await screen.findByRole('cell', { name: 'Old Zone' })).toBeInTheDocument()
    const source = JSON.parse(screen.getByTestId('source-admin-zones').dataset.json ?? '{}') as {
      features: { properties: { id: number; active: boolean } }[]
    }
    expect(source.features.map((f) => f.properties)).toEqual([
      { id: 1, active: true },
      { id: 2, active: false },
    ])
    expect(screen.getByTestId('layer-admin-zones-inactive')).toBeInTheDocument()
    expect(screen.getByText('Inactive zone (dashed)')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Show Downtown on the map' }))
    expect(fakeMap.fitBounds).toHaveBeenCalledWith([31.23, 30.04, 31.24, 30.05], expect.anything())
    expect(screen.getByTestId('layer-admin-zones-selected-fill')).toHaveAttribute('data-filter', JSON.stringify(['==', ['get', 'id'], 1]))
    expect(screen.getByText('Downtown').closest('tr')).toHaveClass('bg-primary-subtle')
  })

  it('draws 5 points, closes the shape and POSTs one closed ring with 6-decimal coordinates', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'POST' && url === URL ? json({ id: 9, name: 'Tahrir', is_active: true, boundary: {} }, 201) : undefined,
    )
    await openNew(user)
    await user.type(within(dialog()).getByLabelText('Name'), 'Tahrir')
    for (const [lng, lat] of TAHRIR) click(lng, lat)
    await user.click(within(dialog()).getByRole('button', { name: 'Close shape' }))
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'POST', URL)[0]!)).toEqual({
      name: 'Tahrir',
      boundary: {
        type: 'Polygon',
        coordinates: [[[31.2335, 30.0455], [31.2368, 30.0462], [31.2381, 30.0438], [31.2357, 30.042], [31.2329, 30.0434], [31.2335, 30.0455]]],
      },
    })
    expect(lastToast()?.title).toBe('Zone Tahrir added.')
  })

  it('a bow-tie shows the crossing warning and is not sent; an open shape asks to close it', async () => {
    const user = userEvent.setup()
    const fetchMock = setup()
    await openNew(user)
    await user.type(within(dialog()).getByLabelText('Name'), 'Bow tie')
    click(31.23, 30.04)
    click(31.24, 30.05)
    click(31.24, 30.04)
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(within(dialog()).getByTestId('polygon-message')).toHaveTextContent('Close the shape before saving.')

    click(31.23, 30.05)
    await user.click(within(dialog()).getByRole('button', { name: 'Close shape' }))
    const message = within(dialog()).getByTestId('polygon-message')
    expect(message).toHaveTextContent('The edges cross. Move a point.')
    expect(message).toHaveClass('text-warning')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(calls(fetchMock, 'POST', URL)).toHaveLength(0)
  })

  it('a pasted shape the server rejects shows the INVALID_GEOMETRY message under the map', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) => (init?.method === 'POST' && url === URL ? json(INVALID_GEOMETRY, 422) : undefined))
    await openNew(user)
    await user.type(within(dialog()).getByLabelText('Name'), 'Figure eight')
    await user.click(within(dialog()).getByRole('button', { name: 'Paste GeoJSON' }))
    // Touches itself at (31.24, 30.05): passes the client crossing check, ST_IsValid rejects it.
    const figureEight = {
      type: 'Feature',
      properties: {},
      geometry: {
        type: 'Polygon',
        coordinates: [[[31.23, 30.04], [31.25, 30.04], [31.24, 30.05], [31.25, 30.06], [31.23, 30.06], [31.24, 30.05], [31.23, 30.04]]],
      },
    }
    await user.click(within(dialog()).getByLabelText('GeoJSON (Polygon or Feature)'))
    await user.paste(JSON.stringify(figureEight))
    await user.click(within(dialog()).getByRole('button', { name: 'Use this shape' }))
    expect(within(dialog()).getByTestId('polygon-count')).toHaveTextContent('Points: 6')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    expect(await within(dialog()).findByText('The shape is not valid. Check that the edges do not cross.')).toBeInTheDocument()
    expect(calls(fetchMock, 'POST', URL)).toHaveLength(1)
  })

  it('a paste that is not a polygon shows the parse message', async () => {
    const user = userEvent.setup()
    setup()
    await openNew(user)
    await user.click(within(dialog()).getByRole('button', { name: 'Paste GeoJSON' }))
    await user.click(within(dialog()).getByLabelText('GeoJSON (Polygon or Feature)'))
    await user.paste('{"type":"Point","coordinates":[31.2,30.0]}')
    await user.click(within(dialog()).getByRole('button', { name: 'Use this shape' }))
    expect(within(dialog()).getByText('Paste a GeoJSON Polygon, or a Feature with one.')).toBeInTheDocument()
  })

  it('edit: shows "Existing reports keep their zone." and sends only the new name', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'PATCH' && url === `${URL}/1` ? json({ ...zones[0], name: 'Downtown Cairo' }) : undefined,
    )
    await user.click(await screen.findByRole('button', { name: 'Edit Downtown' }))
    expect(within(dialog()).getByTestId('zone-keep-note')).toHaveTextContent('Existing reports keep their zone.')
    expect(within(dialog()).getByTestId('polygon-count')).toHaveTextContent('Points: 4')
    expect(within(dialog()).getByRole('button', { name: 'Save' })).toBeDisabled()
    await user.type(within(dialog()).getByLabelText('Name'), ' Cairo')
    await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${URL}/1`)[0]!)).toEqual({ name: 'Downtown Cairo' })
  })

  it('503 on create: "Wait N s" and the drawn shape is kept', async () => {
    const user = userEvent.setup()
    setup((_url, init) =>
      init?.method === 'POST' ? json(problemBody(503, 'SERVICE_UNAVAILABLE'), 503, { 'Retry-After': '4' }) : undefined,
    )
    await openNew(user)
    await user.type(within(dialog()).getByLabelText('Name'), 'Tahrir')
    for (const [lng, lat] of TAHRIR.slice(0, 4)) click(lng, lat)
    await user.click(within(dialog()).getByRole('button', { name: 'Close shape' }))
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(await within(dialog()).findByRole('button', { name: 'Wait 4 s' })).toBeDisabled()
    expect(within(dialog()).getByTestId('polygon-count')).toHaveTextContent('Points: 4')
  })
})
