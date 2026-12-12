import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { categories, CODE_ALREADY_EXISTS, departments, problemBody } from '../test/fixtures'
import { bodyOf, calls, json, lastToast, mockFetch, renderWithClient, resetAll, signInManager } from '../test/render'
import { CategoriesTable } from './CategoriesTable'

const LIST = '/api/civic/categories?include_inactive=true'
const POST = '/api/civic/categories'

beforeEach(signInManager)
afterEach(resetAll)

function setup(write?: (url: string, init: RequestInit | undefined) => Response | undefined) {
  const fetchMock = mockFetch((url, init) => {
    if ((init?.method ?? 'GET') === 'GET' && url === LIST) return json(categories)
    if ((init?.method ?? 'GET') === 'GET' && url === '/api/civic/departments') return json(departments)
    return write?.(url, init)
  })
  renderWithClient(<CategoriesTable />)
  return fetchMock
}
const dialog = () => screen.getByRole('dialog')

async function openCreate(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByText('BROKEN_BENCH')
  await user.click(screen.getByRole('button', { name: 'New category' }))
}

describe('CategoriesTable (R3)', () => {
  it('reads every category (include_inactive=true): order, code, name by code, department, SLA, Active', async () => {
    const fetchMock = setup()
    const row = (await screen.findByText('ROADS_PAVEMENT')).closest('tr')!
    // Known code → translated label (categoryLabel), unknown code → the API name.
    expect(within(row).getByRole('cell', { name: 'Roads & pavement' })).toBeInTheDocument()
    expect(within(row).getByRole('cell', { name: 'Roads' })).toBeInTheDocument()
    expect(within(row).getByRole('cell', { name: '72 h' })).toBeInTheDocument()
    const bench = screen.getByText('BROKEN_BENCH').closest('tr')!
    expect(within(bench).getByRole('cell', { name: 'Broken bench' })).toBeInTheDocument()
    expect(within(bench).getByRole('cell', { name: 'Old Department (inactive)' })).toBeInTheDocument()
    expect(within(bench).getByRole('switch')).toHaveAttribute('aria-checked', 'false')
    expect(calls(fetchMock, 'GET', LIST)).toHaveLength(1)
  })

  it('creates a category under a department (inactive ones labelled), no sort_order when empty, QA 5.5 toast', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'POST' && url === POST
        ? json({ id: 9, code: 'PARKS_MAINT_TREES', name: 'Fallen trees', department_id: 2, sla_hours: 48, sort_order: 8, is_active: true }, 201)
        : undefined,
    )
    await openCreate(user)
    const select = within(dialog()).getByLabelText('Department')
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Roads',
      'Street Lighting',
      'Old Department (inactive)',
    ])
    expect(select).toHaveValue('1')
    await user.type(within(dialog()).getByLabelText('Code'), 'PARKS_MAINT_TREES')
    await user.type(within(dialog()).getByLabelText('Name'), 'Fallen trees')
    await user.selectOptions(select, '2')
    await user.type(within(dialog()).getByLabelText('SLA hours'), '48')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'POST', POST)[0]!)).toEqual({
      code: 'PARKS_MAINT_TREES',
      name: 'Fallen trees',
      department_id: 2,
      sla_hours: 48,
    })
    expect(lastToast()).toMatchObject({ tone: 'success', title: 'Category added. Citizens see it within a minute.' })
    await waitFor(() => expect(calls(fetchMock, 'GET', LIST).length).toBe(2))
  })

  it('client checks: SLA 1–720 and sort order 0–32767; nothing is sent', async () => {
    const user = userEvent.setup()
    const fetchMock = setup()
    await openCreate(user)
    await user.type(within(dialog()).getByLabelText('Code'), 'NEW_CAT')
    await user.type(within(dialog()).getByLabelText('Name'), 'New')
    await user.type(within(dialog()).getByLabelText('SLA hours'), '721')
    await user.type(within(dialog()).getByLabelText('Sort order (optional)'), '-1')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(within(dialog()).getByText('Enter a whole number from 1 to 720.')).toBeInTheDocument()
    expect(within(dialog()).getByText('Enter a whole number from 0 to 32767.')).toBeInTheDocument()
    expect(calls(fetchMock, 'POST', POST)).toHaveLength(0)
  })

  it('409 CODE_ALREADY_EXISTS under the code; 422 VALIDATION_FAILED errors[].field under each field', async () => {
    const user = userEvent.setup()
    let attempt = 0
    setup((url, init) => {
      if (init?.method !== 'POST' || url !== POST) return undefined
      attempt += 1
      return attempt === 1
        ? json(CODE_ALREADY_EXISTS, 409)
        : json(
            problemBody(422, 'VALIDATION_FAILED', {
              errors: [{ field: 'department_id', code: 'INVALID', message: 'No department with this id.' }],
            }),
            422,
          )
    })
    await openCreate(user)
    await user.type(within(dialog()).getByLabelText('Code'), 'ROADS_PAVEMENT')
    await user.type(within(dialog()).getByLabelText('Name'), 'Dup')
    await user.type(within(dialog()).getByLabelText('SLA hours'), '24')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(await within(dialog()).findByText('This code is already used.')).toBeInTheDocument()

    await user.type(within(dialog()).getByLabelText('Code'), 'X')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(await within(dialog()).findByText('No department with this id.')).toBeInTheDocument()
    expect(within(dialog()).getByLabelText('Department')).toHaveAttribute('aria-invalid', 'true')
  })

  it('edit: code read-only, PATCH sends only what changed', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'PATCH' && url === `${POST}/7` ? json({ ...categories[1], sla_hours: 24, department_id: 2 }) : undefined,
    )
    await user.click(await screen.findByRole('button', { name: 'Edit Broken bench' }))
    expect(within(dialog()).getByText('BROKEN_BENCH')).toBeInTheDocument()
    expect(within(dialog()).getByRole('button', { name: 'Save' })).toBeDisabled()
    const sla = within(dialog()).getByLabelText('SLA hours')
    await user.clear(sla)
    await user.type(sla, '24')
    await user.selectOptions(within(dialog()).getByLabelText('Department'), '2')
    await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${POST}/7`)[0]!)).toEqual({ department_id: 2, sla_hours: 24 })
  })

  it('deactivate confirm says citizens stop seeing it within a minute → PATCH {is_active:false}', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'PATCH' && url === `${POST}/1` ? json({ ...categories[0], is_active: false }) : undefined,
    )
    await user.click(await screen.findByRole('switch', { name: 'Active: Roads & pavement' }))
    expect(within(dialog()).getByRole('heading', { name: 'Deactivate Roads & pavement?' })).toBeInTheDocument()
    expect(
      within(dialog()).getByText('Citizens stop seeing this category in the app within a minute. Existing reports are not changed.'),
    ).toBeInTheDocument()
    await user.click(within(dialog()).getByRole('button', { name: 'Deactivate' }))
    await waitFor(() => expect(calls(fetchMock, 'PATCH', `${POST}/1`)).toHaveLength(1))
    expect(bodyOf(calls(fetchMock, 'PATCH', `${POST}/1`)[0]!)).toEqual({ is_active: false })
  })

  it('503 on deactivate keeps the confirm dialog with "Wait N s"', async () => {
    const user = userEvent.setup()
    setup((_url, init) =>
      init?.method === 'PATCH' ? json(problemBody(503, 'SERVICE_UNAVAILABLE'), 503, { 'Retry-After': '3' }) : undefined,
    )
    await user.click(await screen.findByRole('switch', { name: 'Active: Roads & pavement' }))
    await user.click(within(dialog()).getByRole('button', { name: 'Deactivate' }))
    expect(await within(dialog()).findByRole('button', { name: 'Wait 3 s' })).toBeDisabled()
  })
})
