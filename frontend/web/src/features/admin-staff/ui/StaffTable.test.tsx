import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { queryKeys } from '@/shared/api/queryKeys'
import { useSession } from '@/shared/auth/session'
import { MONA_ID, PHONES, problemBody, staffPage1, staffPage2 } from '../test/fixtures'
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
  spyConsole,
  type Route,
} from '../test/render'
import { StaffTable } from './StaffTable'

const STAFF = '/api/identity/staff'
const PAGE_1 = `${STAFF}?limit=50`
const DINA = staffPage1[1]!

beforeEach(() =>
  useSession.getState().setSession({
    accessToken: 'a',
    refreshToken: 'r',
    user: {
      id: MONA_ID,
      fullName: 'Mona Manager',
      role: 'MANAGER',
      kycStatus: 'VERIFIED',
    },
  }),
)
afterEach(resetAll)

function setup(write?: Route) {
  const fetchMock = mockFetch((url, init) => {
    const method = init?.method ?? 'GET'
    if (method === 'GET' && url === PAGE_1) return json({ items: staffPage1, next_cursor: 'c2' })
    if (method === 'GET' && url === `${PAGE_1}&cursor=c2`) return json({ items: staffPage2, next_cursor: null })
    if (method === 'GET' && url === `${STAFF}?role=WORKER&limit=50`) return json({ items: staffPage2, next_cursor: null })
    return write?.(url, init)
  })
  const view = renderWithClient(<StaffTable />)
  return { fetchMock, client: view.client }
}

const dialog = () => screen.getByRole('dialog')
const created = {
  id: '11111111-0000-4000-8000-000000000099',
  full_name: 'Test Worker',
  phone_number: PHONES[3],
  role: 'WORKER' as const,
  is_active: true,
  created_at: '2026-12-12T10:00:00Z',
}

describe('StaffTable (R3)', () => {
  it('lists staff: name, phone (mono, LTR), role badge, Active, created; "Load more" follows the cursor', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup()
    const phone = await screen.findByText(PHONES[1])
    expect(phone).toHaveClass('font-mono', 'tnum')
    expect(phone).toHaveAttribute('dir', 'ltr')
    const row = phone.closest('tr')!
    expect(within(row).getAllByRole('cell', { name: 'Dispatcher' })[0]!.querySelector('svg')).not.toBeNull()
    expect(within(row).getByRole('switch', { name: 'Active: Dina Dispatcher' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.queryByText('Omar Roads Worker')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Load more' }))
    expect(await screen.findByText('Omar Roads Worker')).toBeInTheDocument()
    expect(calls(fetchMock, 'GET', `${PAGE_1}&cursor=c2`)).toHaveLength(1)
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })

  it('role chips filter the list with ?role=', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup()
    await screen.findByText('Dina Dispatcher')
    const chips = screen.getByRole('group', { name: 'Filter by role' })
    expect(within(chips).getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')
    await user.click(within(chips).getByRole('button', { name: 'Worker' }))
    expect(await screen.findByText('Omar Roads Worker')).toBeInTheDocument()
    expect(screen.queryByText('Dina Dispatcher')).not.toBeInTheDocument()
    expect(calls(fetchMock, 'GET', `${STAFF}?role=WORKER&limit=50`)).toHaveLength(1)
  })

  it('creates a staff account (Arabic-Indic digits → ASCII), then shows the set-password instructions', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'POST' && url === STAFF ? json({ user: created }, 201) : undefined,
    )
    await screen.findByText('Dina Dispatcher')
    await user.click(screen.getByRole('button', { name: 'New staff account' }))
    await user.type(within(dialog()).getByLabelText('Full name'), ' Test Worker ')
    await user.type(within(dialog()).getByLabelText('Phone number'), '٠١٠ ٠٠٠٠ ٠١٩٩')
    expect(within(dialog()).getByLabelText('Role')).toHaveValue('WORKER')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))

    const panel = await screen.findByTestId('staff-created')
    expect(bodyOf(calls(fetchMock, 'POST', STAFF)[0]!)).toEqual({
      full_name: 'Test Worker',
      phone_number: '01000000199',
      role: 'WORKER',
    })
    expect(within(panel).getByText(PHONES[3])).toBeInTheDocument()
    expect(within(panel).getByText(/open “Set or reset password” on the console sign-in page/)).toBeInTheDocument()
    expect(lastToast()?.title).toBe('Staff account for Test Worker created.')
    await user.click(screen.getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await waitFor(() => expect(calls(fetchMock, 'GET', PAGE_1).length).toBe(2))
  })

  it('checks the fields before sending (required, phone format)', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup()
    await screen.findByText('Dina Dispatcher')
    await user.click(screen.getByRole('button', { name: 'New staff account' }))
    await user.type(within(dialog()).getByLabelText('Phone number'), '0100')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(within(dialog()).getByText('This field is required.')).toBeInTheDocument()
    expect(within(dialog()).getByText(/Enter an Egyptian mobile number/)).toBeInTheDocument()
    expect(calls(fetchMock, 'POST', STAFF)).toHaveLength(0)
  })

  it('409 PHONE_ALREADY_REGISTERED shows under the phone field and clears on edit', async () => {
    const user = userEvent.setup()
    setup((_url, init) => (init?.method === 'POST' ? json(problemBody(409, 'PHONE_ALREADY_REGISTERED'), 409) : undefined))
    await screen.findByText('Dina Dispatcher')
    await user.click(screen.getByRole('button', { name: 'New staff account' }))
    await user.type(within(dialog()).getByLabelText('Full name'), 'Test Worker')
    const phone = within(dialog()).getByLabelText('Phone number')
    await user.type(phone, '01000000199')
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    expect(await within(dialog()).findByText('This phone number already has an account.')).toBeInTheDocument()
    expect(phone).toHaveAccessibleDescription(/This phone number already has an account\./)
    await user.type(phone, '{Backspace}')
    expect(within(dialog()).queryByText('This phone number already has an account.')).not.toBeInTheDocument()
  })

  it('changes a role with PATCH {role} and toasts without the phone number', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'PATCH' && url === `${STAFF}/${DINA.id}` ? json({ user: { ...DINA, role: 'MANAGER' } }) : undefined,
    )
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Role of Dina Dispatcher' }), 'MANAGER')
    await waitFor(() => expect(calls(fetchMock, 'PATCH', `${STAFF}/${DINA.id}`)).toHaveLength(1))
    expect(bodyOf(calls(fetchMock, 'PATCH', `${STAFF}/${DINA.id}`)[0]!)).toEqual({ role: 'MANAGER' })
    await waitFor(() => expect(lastToast()?.title).toMatch(/^Dina Dispatcher is now: Manager\./))
  })

  it('deactivates after the confirm: PATCH {is_active:false}', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup((url, init) =>
      init?.method === 'PATCH' && url === `${STAFF}/${DINA.id}` ? json({ user: { ...DINA, is_active: false } }) : undefined,
    )
    await user.click(await screen.findByRole('switch', { name: 'Active: Dina Dispatcher' }))
    const confirm = screen.getByRole('dialog', {
      name: 'Deactivate Dina Dispatcher?',
    })
    expect(within(confirm).getByText(/signed out everywhere/)).toBeInTheDocument()
    expect(calls(fetchMock, 'PATCH', `${STAFF}/${DINA.id}`)).toHaveLength(0)
    await user.click(within(confirm).getByRole('button', { name: 'Deactivate' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(bodyOf(calls(fetchMock, 'PATCH', `${STAFF}/${DINA.id}`)[0]!)).toEqual({ is_active: false })
  })

  it('blocks changes to your own account: own Active switch and role select are disabled', async () => {
    setup()
    const own = await screen.findByRole('switch', {
      name: 'Active: Mona Manager',
    })
    expect(own).toBeDisabled()
    expect(screen.getByRole('combobox', { name: 'Role of Mona Manager' })).toBeDisabled()
    expect(screen.getByText('(you)')).toBeInTheDocument()
    expect(screen.getByRole('switch', { name: 'Active: Dina Dispatcher' })).toBeEnabled()
  })

  it('every staff write invalidates the identity.staff() prefix (the crew picker list too)', async () => {
    const user = userEvent.setup()
    const { client } = setup((_url, init) => (init?.method === 'PATCH' ? json({ user: { ...DINA, role: 'WORKER' } }) : undefined))
    const pickerKey = queryKeys.identity.staff({
      role: 'WORKER',
      scope: 'all',
    })
    client.setQueryData(pickerKey, [])
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Role of Dina Dispatcher' }), 'WORKER')
    await waitFor(() => expect(client.getQueryState(pickerKey)?.isInvalidated).toBe(true))
  })

  it('R4: no phone number in query keys, mutation keys, URLs, toasts or console output', async () => {
    const user = userEvent.setup()
    const console = spyConsole()
    const toasts = recordToasts()
    const { fetchMock, client } = setup((_url, init) => {
      if (init?.method === 'POST') return json({ user: created }, 201)
      if (init?.method === 'PATCH')
        return json(problemBody(503, 'SERVICE_UNAVAILABLE'), 503, {
          'Retry-After': '3',
        })
      return undefined
    })
    await screen.findByText('Dina Dispatcher')
    await user.click(screen.getByRole('button', { name: 'New staff account' }))
    await user.type(within(dialog()).getByLabelText('Full name'), 'Test Worker')
    await user.type(within(dialog()).getByLabelText('Phone number'), PHONES[3])
    await user.click(within(dialog()).getByRole('button', { name: 'Create' }))
    await screen.findByTestId('staff-created')
    await user.click(screen.getByRole('button', { name: 'Done' }))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Role of Dina Dispatcher' }), 'WORKER')
    await waitFor(() => expect(lastToast()?.tone).toBe('warning'))
    expectNoPhoneLeak(client, fetchMock, toasts.seen, console.lines, PHONES)
    toasts.unsubscribe()
    console.restore()
  })
})
