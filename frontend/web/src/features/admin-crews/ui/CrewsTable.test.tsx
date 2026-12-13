import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import {
  crews,
  departments,
  MEMBER_NOT_FOUND,
  members,
  OMAR_ID,
  PHONES,
  problemBody,
  TEST_WORKER_ID,
  workers,
  zones,
} from '../test/fixtures'
import {
  bodyOf,
  calls,
  expectNoPhoneLeak,
  json,
  lastToast,
  mockFetch,
  recordToasts,
  renderWithClient,
  resetAll,
  signInManager,
  spyConsole,
  type Route,
} from '../test/render'
import { CrewsTable } from './CrewsTable'

const CREWS = '/api/civic/crews'
const WORKERS_PAGE_1 = '/api/identity/staff?role=WORKER&limit=100'

beforeEach(signInManager)
afterEach(resetAll)

function setup(write?: Route, memberList = members) {
  const fetchMock = mockFetch((url, init) => {
    const method = init?.method ?? 'GET'
    if (method === 'GET' && url === CREWS) return json(crews)
    if (method === 'GET' && url === '/api/civic/zones') return json(zones)
    if (method === 'GET' && url === '/api/civic/departments') return json(departments)
    if (method === 'GET' && url === `${CREWS}/1/members`) return json(memberList)
    if (method === 'GET' && url === `${CREWS}/5/members`) return json([])
    if (method === 'GET' && url === WORKERS_PAGE_1) return json({ items: workers.slice(0, 2), next_cursor: 'c2' })
    if (method === 'GET' && url === `${WORKERS_PAGE_1}&cursor=c2`) return json({ items: workers.slice(2), next_cursor: null })
    return write?.(url, init)
  })
  const view = renderWithClient(<CrewsTable />)
  return { fetchMock, client: view.client }
}

const dialog = () => screen.getByRole('dialog')

async function openMembers(user: ReturnType<typeof userEvent.setup>, name = 'Downtown Roads Crew') {
  await screen.findByRole('cell', { name })
  await user.click(screen.getByRole('button', { name: `Members of ${name}` }))
  return screen.findByRole('dialog', { name: `${name}: members` })
}

describe('CrewsTable (R1)', () => {
  it('lists crews with zone, department (inactive labelled), Active switch and "—" member count', async () => {
    setup()
    const row = (await screen.findByRole('cell', { name: 'Downtown Roads Crew' })).closest('tr')!
    expect(within(row).getByRole('cell', { name: 'Downtown' })).toBeInTheDocument()
    expect(within(row).getByRole('cell', { name: 'Roads' })).toBeInTheDocument()
    expect(within(row).getByText('—')).toBeInTheDocument()
    expect(within(row).getByRole('switch', { name: 'Active: Downtown Roads Crew' })).toHaveAttribute('aria-checked', 'true')
    const old = screen.getByRole('cell', { name: 'Old Crew' }).closest('tr')!
    expect(within(old).getByText('Old Zone (inactive)')).toBeInTheDocument()
    expect(within(old).getByRole('switch')).toHaveAttribute('aria-checked', 'false')
  })

  it('creates a crew: name + zone + department selects (inactive options labelled), POST, toast, crews reloaded', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'POST' && url === CREWS
        ? json(
            {
              id: 9,
              name: 'Zamalek Roads Crew',
              zone_id: 2,
              department_id: 1,
              is_active: true,
            },
            201,
          )
        : undefined,
    )
    await screen.findByRole('cell', { name: 'Downtown Roads Crew' })
    await user.click(screen.getByRole('button', { name: 'New crew' }))
    // Submit empty: every field is required.
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(within(dialog()).getAllByText('This field is required.')).toHaveLength(3)
    await user.type(within(dialog()).getByLabelText('Name'), ' Zamalek Roads Crew ')
    const zone = within(dialog()).getByLabelText('Zone')
    expect(within(zone).getByRole('option', { name: 'Old Zone (inactive)' })).toBeInTheDocument()
    await user.selectOptions(zone, '2')
    await user.selectOptions(within(dialog()).getByLabelText('Department'), '1')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'POST', CREWS)[0]!)).toEqual({
      name: 'Zamalek Roads Crew',
      zone_id: 2,
      department_id: 1,
    })
    expect(lastToast()?.title).toBe('Crew Zamalek Roads Crew added.')
    await waitFor(() => expect(calls(fetchMock, 'GET', CREWS).length).toBe(2))
  })

  it('edits: Save disabled until a change, PATCH holds only the changed field', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'PATCH' && url === `${CREWS}/1` ? json({ ...crews[0], zone_id: 2 }) : undefined,
    )
    await screen.findByRole('cell', { name: 'Downtown Roads Crew' })
    await user.click(screen.getByRole('button', { name: 'Edit Downtown Roads Crew' }))
    const save = within(dialog()).getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled()
    await user.selectOptions(within(dialog()).getByLabelText('Zone'), '2')
    expect(save).toBeEnabled()
    await user.click(save)
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${CREWS}/1`)[0]!)).toEqual({
      zone_id: 2,
    })
  })

  it('shows a 422 field error under the zone select', async () => {
    const user = userEvent.setup()
    setup((_url, init) =>
      init?.method === 'PATCH'
        ? json(
            problemBody(422, 'VALIDATION_FAILED', {
              errors: [{ field: 'zone_id', code: 'INVALID', message: 'Unknown zone.' }],
            }),
            422,
          )
        : undefined,
    )
    await screen.findByRole('cell', { name: 'Downtown Roads Crew' })
    await user.click(screen.getByRole('button', { name: 'Edit Downtown Roads Crew' }))
    await user.selectOptions(within(dialog()).getByLabelText('Zone'), '2')
    await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
    expect(await within(dialog()).findByText('Unknown zone.')).toBeInTheDocument()
    expect(within(dialog()).getByLabelText('Zone')).toHaveAttribute('aria-invalid', 'true')
  })

  it('a 404 on edit closes the dialog, reloads and toasts', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((_url, init) => (init?.method === 'PATCH' ? json(problemBody(404, 'NOT_FOUND'), 404) : undefined))
    await screen.findByRole('cell', { name: 'Downtown Roads Crew' })
    await user.click(screen.getByRole('button', { name: 'Edit Downtown Roads Crew' }))
    await user.clear(within(dialog()).getByLabelText('Name'))
    await user.type(within(dialog()).getByLabelText('Name'), 'Renamed')
    await user.click(within(dialog()).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(lastToast()?.title).toBe('This item no longer exists. The list was reloaded.')
    await waitFor(() => expect(calls(fetchMock, 'GET', CREWS).length).toBe(2))
  })

  it('deactivates only after the confirm that says what it does; PATCH {is_active:false}', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'PATCH' && url === `${CREWS}/1` ? json({ ...crews[0], is_active: false }) : undefined,
    )
    await user.click(
      await screen.findByRole('switch', {
        name: 'Active: Downtown Roads Crew',
      }),
    )
    const confirm = screen.getByRole('dialog', {
      name: 'Deactivate Downtown Roads Crew?',
    })
    expect(within(confirm).getByText("It can't receive new jobs. Jobs it already has stay with it.")).toBeInTheDocument()
    expect(calls(fetchMock, 'PATCH', `${CREWS}/1`)).toHaveLength(0)
    await user.click(within(confirm).getByRole('button', { name: 'Deactivate' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${CREWS}/1`)[0]!)).toEqual({
      is_active: false,
    })
    expect(lastToast()?.title).toBe('Downtown Roads Crew is deactivated.')
  })

  it('a 503 on deactivate shows "Wait N s" and keeps the confirm open', async () => {
    const user = userEvent.setup()
    setup((_url, init) =>
      init?.method === 'PATCH'
        ? json(problemBody(503, 'SERVICE_UNAVAILABLE'), 503, {
            'Retry-After': '5',
          })
        : undefined,
    )
    await user.click(
      await screen.findByRole('switch', {
        name: 'Active: Downtown Roads Crew',
      }),
    )
    await user.click(screen.getByTestId('confirm-action'))
    expect(await screen.findByRole('button', { name: 'Wait 5 s' })).toBeDisabled()
  })
})

describe('MembersPanel (R2)', () => {
  it('lists members (Lead badge, joined date) and fills the member count; hint says several crews are allowed', async () => {
    const user = userEvent.setup()
    setup()
    const panel = await openMembers(user)
    expect(await within(panel).findByText('Omar Roads Worker')).toBeInTheDocument()
    expect(within(panel).getByText('Lead')).toBeInTheDocument()
    expect(within(panel).getByText(/Joined .*2026/)).toBeInTheDocument()
    expect(within(panel).getByText(/A worker can be in several crews/)).toBeInTheDocument()
    await user.keyboard('{Escape}')
    const row = screen.getByRole('cell', { name: 'Downtown Roads Crew' }).closest('tr')!
    await waitFor(() => expect(within(row).getByText('1')).toBeInTheDocument())
  })

  it('adds a worker with the keyboard: all cursor pages loaded, members and inactive staff hidden, POST {user_id, display_name, is_lead}', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'POST' && url === `${CREWS}/1/members`
        ? json(
            {
              crew_id: 1,
              user_id: TEST_WORKER_ID,
              display_name: 'Test Worker',
              is_lead: false,
              joined_at: '2026-12-12T10:00:00Z',
            },
            201,
          )
        : undefined,
    )
    const panel = await openMembers(user)
    const search = await within(panel).findByRole('combobox', {
      name: 'Find a worker',
    })
    await user.click(search)
    const list = within(panel).getByRole('listbox')
    // Omar is already a member; Gone Worker is inactive.
    expect(
      within(list)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Karim Paving', 'Test Worker'])
    await user.type(search, 'test')
    await user.keyboard('{Enter}')
    expect(search).toHaveValue('Test Worker')
    await user.click(within(panel).getByRole('button', { name: 'Add worker' }))

    await waitFor(() => expect(calls(fetchMock, 'POST', `${CREWS}/1/members`)).toHaveLength(1))
    expect(bodyOf(calls(fetchMock, 'POST', `${CREWS}/1/members`)[0]!)).toEqual({
      user_id: TEST_WORKER_ID,
      display_name: 'Test Worker',
      is_lead: false,
    })
    await waitFor(() => expect(lastToast()?.title).toBe('Test Worker added to Downtown Roads Crew.'))
    expect(calls(fetchMock, 'GET', `${WORKERS_PAGE_1}&cursor=c2`)).toHaveLength(1)
    await waitFor(() => expect(calls(fetchMock, 'GET', `${CREWS}/1/members`).length).toBe(2))
  })

  it('lead toggle POSTs again with the member name and the new is_lead', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'POST' && url === `${CREWS}/1/members` ? json({ ...members[0], is_lead: false }) : undefined,
    )
    const panel = await openMembers(user)
    await user.click(
      await within(panel).findByRole('switch', {
        name: 'Crew lead: Omar Roads Worker',
      }),
    )
    await waitFor(() => expect(calls(fetchMock, 'POST', `${CREWS}/1/members`)).toHaveLength(1))
    expect(bodyOf(calls(fetchMock, 'POST', `${CREWS}/1/members`)[0]!)).toEqual({
      user_id: OMAR_ID,
      display_name: 'Omar Roads Worker',
      is_lead: false,
    })
    await waitFor(() => expect(lastToast()?.title).toBe('Omar Roads Worker is no longer a crew lead.'))
  })

  it('removes a member after the confirm → DELETE → 204', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'DELETE' && url === `${CREWS}/1/members/${OMAR_ID}` ? new Response(null, { status: 204 }) : undefined,
    )
    const panel = await openMembers(user)
    await user.click(
      await within(panel).findByRole('button', {
        name: 'Remove Omar Roads Worker',
      }),
    )
    const confirm = screen.getByRole('dialog', {
      name: 'Remove Omar Roads Worker from Downtown Roads Crew?',
    })
    expect(within(confirm).getByText("They stop seeing this crew's jobs.")).toBeInTheDocument()
    await user.click(within(confirm).getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(calls(fetchMock, 'DELETE', `${CREWS}/1/members/${OMAR_ID}`)).toHaveLength(1))
    await waitFor(() => expect(lastToast()?.title).toBe('Omar Roads Worker removed from Downtown Roads Crew.'))
  })

  it('a 404 on remove (already removed) closes the confirm, reloads and toasts', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((_url, init) => (init?.method === 'DELETE' ? json(MEMBER_NOT_FOUND, 404) : undefined))
    const panel = await openMembers(user)
    await user.click(
      await within(panel).findByRole('button', {
        name: 'Remove Omar Roads Worker',
      }),
    )
    await user.click(screen.getByTestId('confirm-action'))
    await waitFor(() => expect(lastToast()?.title).toBe('This item no longer exists. The list was reloaded.'))
    await waitFor(() => expect(calls(fetchMock, 'GET', `${CREWS}/1/members`).length).toBeGreaterThanOrEqual(2))
  })

  it('an inactive crew offers no "Add worker" and loads no staff', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup()
    const panel = await openMembers(user, 'Old Crew')
    expect(await within(panel).findByTestId('crew-inactive-note')).toHaveTextContent(
      'This crew is inactive. Reactivate it to add workers.',
    )
    expect(within(panel).queryByRole('combobox')).not.toBeInTheDocument()
    expect(calls(fetchMock, 'GET', WORKERS_PAGE_1)).toHaveLength(0)
  })

  it('maps a CREW_INACTIVE answer inline in the panel and keeps the choice', async () => {
    const user = userEvent.setup()
    setup((_url, init) => (init?.method === 'POST' ? json(problemBody(422, 'CREW_INACTIVE'), 422) : undefined))
    const panel = await openMembers(user)
    await user.click(await within(panel).findByRole('combobox'))
    await user.click(within(panel).getByRole('option', { name: 'Karim Paving' }))
    await user.click(within(panel).getByRole('button', { name: 'Add worker' }))
    expect(await within(panel).findByRole('alert')).toHaveTextContent(
      /This crew is inactive, so it can't take new workers or jobs/,
    )
    expect(within(panel).getByRole('combobox')).toHaveValue('Karim Paving')
  })

  it('R4: no phone number in query keys, mutation keys, URLs, toasts or console output', async () => {
    const user = userEvent.setup()
    const console = spyConsole()
    const toasts = recordToasts()
    const { fetchMock, client } = setup((_url, init) =>
      init?.method === 'POST'
        ? json(
            {
              ...members[0],
              user_id: KARIM,
              display_name: 'Karim Paving',
              is_lead: true,
            },
            201,
          )
        : undefined,
    )
    const panel = await openMembers(user)
    await user.click(await within(panel).findByRole('combobox'))
    await user.click(within(panel).getByRole('option', { name: 'Karim Paving' }))
    await user.click(within(panel).getByRole('checkbox', { name: 'Make crew lead' }))
    await user.click(within(panel).getByRole('button', { name: 'Add worker' }))
    await waitFor(() => expect(lastToast()?.title).toBe('Karim Paving added to Downtown Roads Crew.'))
    expect(within(panel).queryByText(PHONES[2])).not.toBeInTheDocument()
    expectNoPhoneLeak(client, fetchMock, toasts.seen, console.lines, PHONES)
    toasts.unsubscribe()
    console.restore()
  })
})

const KARIM = workers[2]!.id
