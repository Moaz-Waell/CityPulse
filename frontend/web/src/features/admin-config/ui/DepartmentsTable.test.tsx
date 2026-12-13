import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { CODE_ALREADY_EXISTS, departments, problemBody } from '../test/fixtures'
import { bodyOf, calls, json, lastToast, mockFetch, renderWithClient, resetAll, signInManager } from '../test/render'
import { DepartmentsTable } from './DepartmentsTable'

const URL = '/api/civic/departments'

beforeEach(signInManager)
afterEach(resetAll)

function setup(write?: (url: string, init: RequestInit | undefined) => Response | undefined) {
  const fetchMock = mockFetch((url, init) => {
    if ((init?.method ?? 'GET') === 'GET' && url === URL) return json(departments)
    if (url === '/api/civic/categories?include_inactive=true') return json([])
    return write?.(url, init)
  })
  renderWithClient(<DepartmentsTable />)
  return fetchMock
}

const dialog = () => screen.getByRole('dialog')

describe('DepartmentsTable (R2)', () => {
  it('lists departments: code in mono, name, Active switch, created date', async () => {
    setup()
    expect(await screen.findByRole('cell', { name: 'Street Lighting' })).toBeInTheDocument()
    const code = screen.getByText('ROADS')
    expect(code).toHaveClass('font-mono')
    expect(screen.getByRole('switch', { name: 'Active: Roads' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('switch', { name: 'Active: Old Department' })).toHaveAttribute('aria-checked', 'false')
    expect(screen.getAllByText(/2026/).length).toBeGreaterThan(0)
  })

  it('creates a department: code upper-cased and checked as you type, POST {code, name}, toast, list reloaded', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'POST' && url === URL
        ? json({ id: 9, code: 'PARKS_MAINT', name: 'Parks Maintenance', is_active: true, created_at: '2026-12-12T10:00:00Z' }, 201)
        : undefined,
    )
    await screen.findByText('ROADS')
    await user.click(screen.getByRole('button', { name: 'New department' }))
    const code = within(dialog()).getByLabelText('Code')
    await user.type(code, 'p')
    expect(code).toHaveValue('P')
    expect(within(dialog()).getByText('Use 2–40 capital letters, digits or _, starting with a letter.')).toBeInTheDocument()
    expect(code).toHaveAttribute('aria-invalid', 'true')
    await user.type(code, 'arks_maint')
    expect(code).toHaveValue('PARKS_MAINT')
    expect(code).not.toHaveAttribute('aria-invalid')
    await user.type(within(dialog()).getByLabelText('Name'), '  Parks Maintenance ')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    const [post] = calls(fetchMock, 'POST', URL)
    expect(bodyOf(post!)).toEqual({ code: 'PARKS_MAINT', name: 'Parks Maintenance' })
    expect(lastToast()?.title).toBe('Department Parks Maintenance added.')
    await waitFor(() => expect(calls(fetchMock, 'GET', URL).length).toBe(2))
  })

  it('shows "This code is already used." under the code field on 409 CODE_ALREADY_EXISTS', async () => {
    const user = userEvent.setup()
    setup((url, init) => (init?.method === 'POST' && url === URL ? json(CODE_ALREADY_EXISTS, 409) : undefined))
    await screen.findByText('ROADS')
    await user.click(screen.getByRole('button', { name: 'New department' }))
    await user.type(within(dialog()).getByLabelText('Code'), 'PARKS_MAINT')
    await user.type(within(dialog()).getByLabelText('Name'), 'Parks Maintenance')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    const code = within(dialog()).getByLabelText('Code')
    expect(await within(dialog()).findByText('This code is already used.')).toBeInTheDocument()
    expect(code).toHaveAccessibleDescription(/This code is already used\./)
    // Editing the code clears the server message.
    await user.type(code, 'S')
    expect(within(dialog()).queryByText('This code is already used.')).not.toBeInTheDocument()
  })

  it('edits the name only: code is read-only, Save disabled until something changes, PATCH {name}', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) =>
      init?.method === 'PATCH' && url === `${URL}/1` ? json({ ...departments[0], name: 'Roads & Bridges' }) : undefined,
    )
    await user.click(await screen.findByRole('button', { name: 'Edit Roads' }))
    expect(within(dialog()).queryByLabelText('Code')).not.toBeInTheDocument()
    expect(within(dialog()).getByText('Code (cannot be changed)')).toBeInTheDocument()
    const save = within(dialog()).getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    const name = within(dialog()).getByLabelText('Name')
    await user.clear(name)
    await user.type(name, 'Roads & Bridges')
    await user.click(save)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${URL}/1`)[0]!)).toEqual({ name: 'Roads & Bridges' })
    expect(lastToast()?.title).toBe('Changes saved.')
  })

  it('deactivating asks first and says what it hides; reactivating does not ask', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((url, init) => {
      if (init?.method !== 'PATCH') return undefined
      const body = JSON.parse(String(init.body)) as { is_active: boolean }
      const id = Number(url.split('/').pop())
      return json({ ...departments.find((d) => d.id === id), is_active: body.is_active })
    })
    await user.click(await screen.findByRole('switch', { name: 'Active: Roads' }))
    expect(within(dialog()).getByRole('heading', { name: 'Deactivate Roads?' })).toBeInTheDocument()
    expect(
      within(dialog()).getByText('Its categories disappear from the citizen app within a minute. Existing reports are not changed.'),
    ).toBeInTheDocument()
    expect(calls(fetchMock, 'PATCH', `${URL}/1`)).toHaveLength(0)
    await user.click(within(dialog()).getByRole('button', { name: 'Deactivate' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${URL}/1`)[0]!)).toEqual({ is_active: false })
    expect(lastToast()?.title).toBe('Roads is deactivated.')

    await user.click(screen.getByRole('switch', { name: 'Active: Old Department' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await waitFor(() => expect(calls(fetchMock, 'PATCH', `${URL}/6`)).toHaveLength(1))
    expect(bodyOf(calls(fetchMock, 'PATCH', `${URL}/6`)[0]!)).toEqual({ is_active: true })
  })

  it('503: "Wait N s" on the submit button (disabled) per the §18 rule', async () => {
    const user = userEvent.setup()
    setup((url, init) =>
      init?.method === 'POST' && url === URL ? json(problemBody(503, 'SERVICE_UNAVAILABLE'), 503, { 'Retry-After': '5' }) : undefined,
    )
    await screen.findByText('ROADS')
    await user.click(screen.getByRole('button', { name: 'New department' }))
    await user.type(within(dialog()).getByLabelText('Code'), 'PARKS')
    await user.type(within(dialog()).getByLabelText('Name'), 'Parks')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    const wait = await within(dialog()).findByRole('button', { name: 'Wait 5 s' })
    expect(wait).toBeDisabled()
    expect(within(dialog()).getByRole('alert')).toHaveTextContent('The service is busy right now.')
  })

  it('offline: the dialog stays open with the values', async () => {
    const user = userEvent.setup()
    setup((url, init) => {
      if (init?.method === 'POST' && url === URL) throw new TypeError('Failed to fetch')
      return undefined
    })
    await screen.findByText('ROADS')
    await user.click(screen.getByRole('button', { name: 'New department' }))
    await user.type(within(dialog()).getByLabelText('Code'), 'PARKS')
    await user.type(within(dialog()).getByLabelText('Name'), 'Parks')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(await within(dialog()).findByRole('alert')).toHaveTextContent('No connection.')
    expect(within(dialog()).getByLabelText('Code')).toHaveValue('PARKS')
    expect(within(dialog()).getByLabelText('Name')).toHaveValue('Parks')
  })

  it('a list error offers "Try again" only when the problem is retryable', async () => {
    mockFetch(() => json(problemBody(403, 'AUTH_ROLE_FORBIDDEN', { title: 'Not allowed for your role' }), 403))
    renderWithClient(<DepartmentsTable />)
    expect(await screen.findByText('Not allowed for your role')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument()
  })

  it('a retryable list error (503) offers "Try again"', async () => {
    mockFetch(() => json(problemBody(503, 'SERVICE_UNAVAILABLE', { title: 'Service unavailable' }), 503))
    renderWithClient(<DepartmentsTable />)
    expect(await screen.findByText('Service unavailable')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('404 on edit: closes the dialog, reloads and toasts', async () => {
    const user = userEvent.setup()
    const fetchMock = setup((_url, init) =>
      init?.method === 'PATCH' ? json(problemBody(404, 'NOT_FOUND', { detail: 'No department with this id.' }), 404) : undefined,
    )
    await user.click(await screen.findByRole('button', { name: 'Edit Roads' }))
    await user.type(within(dialog()).getByLabelText('Name'), 'X')
    await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(lastToast()).toMatchObject({ tone: 'warning', title: 'This item no longer exists. The list was reloaded.' })
    await waitFor(() => expect(calls(fetchMock, 'GET', URL).length).toBe(2))
  })
})
