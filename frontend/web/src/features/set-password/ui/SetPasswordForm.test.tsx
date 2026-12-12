import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  bodyOf,
  calls,
  expectNoPhoneLeak,
  json,
  mockFetch,
  recordToasts,
  renderWithClient,
  resetAll,
  spyConsole,
  type Route,
} from '../test/render'
import { SetPasswordForm } from './SetPasswordForm'

const OTP = '/api/identity/otp/request'
const RESET = '/api/identity/auth/password-reset'
const PHONE = '+201000000199'
const OTP_1 = '0f0e0d0c-0000-4000-8000-000000000001'
const OTP_2 = '0f0e0d0c-0000-4000-8000-000000000002'

const problem = (status: number, code: string, extra: Record<string, unknown> = {}, headers: Record<string, string> = {}) =>
  json(
    {
      type: `https://citypulse.local/problems/${code}`,
      title: code,
      status,
      code,
      retryable: status === 503,
      ...extra,
    },
    status,
    headers,
  )

afterEach(() => {
  vi.useRealTimers()
  resetAll()
})

function setup(reset: Route, otp: Route = () => json({ otp_id: OTP_1, expires_in: 300, resend_after: 60 }, 202)) {
  const fetchMock = mockFetch((url, init) => {
    if (init?.method === 'POST' && url === OTP) return otp(url, init)
    if (init?.method === 'POST' && url === RESET) return reset(url, init)
    return undefined
  })
  const view = renderWithClient(
    <MemoryRouter>
      <SetPasswordForm />
    </MemoryRouter>,
  )
  return { fetchMock, client: view.client }
}

async function toStep2(user: ReturnType<typeof userEvent.setup>, phone = '٠١٠٠٠٠٠٠١٩٩') {
  await user.type(screen.getByLabelText('Phone number'), phone)
  await user.click(screen.getByRole('button', { name: 'Send code' }))
  await screen.findByLabelText('6-digit code')
}

async function fillStep2(user: ReturnType<typeof userEvent.setup>, code = '١٢٣٤٥٦') {
  await user.type(screen.getByLabelText('6-digit code'), code)
  await user.type(screen.getByLabelText('New password'), 'roads2026')
  await user.type(screen.getByLabelText('Confirm new password'), 'roads2026')
  await user.click(screen.getByRole('button', { name: 'Set password' }))
}

describe('SetPasswordForm (R5)', () => {
  it('202 → 204: neutral "code on its way", ASCII phone + code, otp_id kept, then "Password set" with a sign-in link', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup(() => new Response(null, { status: 204 }))
    expect(screen.getByText('Step 1 of 2')).toBeInTheDocument()
    await toStep2(user)
    expect(bodyOf(calls(fetchMock, 'POST', OTP)[0]!)).toEqual({
      phone_number: '01000000199',
      purpose: 'RESET',
    })
    expect(screen.getByText('If this number has an account, a code is on its way.')).toBeInTheDocument()
    const code = screen.getByLabelText('6-digit code')
    expect(code).toHaveAttribute('inputmode', 'numeric')
    expect(code).toHaveAttribute('autocomplete', 'one-time-code')
    await fillStep2(user)

    expect(await screen.findByTestId('set-password-done')).toHaveTextContent('Password set. You can sign in now.')
    expect(bodyOf(calls(fetchMock, 'POST', RESET)[0]!)).toEqual({
      otp_id: OTP_1,
      code: '123456',
      new_password: 'roads2026',
    })
    expect(screen.getByRole('link', { name: 'Go to sign in' })).toHaveAttribute('href', '/login')
    // Public calls: no bearer token.
    const headers = new Headers(calls(fetchMock, 'POST', RESET)[0]![1]?.headers)
    expect(headers.has('Authorization')).toBe(false)
  })

  it('checks code, password policy and confirm before sending', async () => {
    const user = userEvent.setup()
    const { fetchMock } = setup(() => undefined)
    await toStep2(user)
    await user.type(screen.getByLabelText('6-digit code'), '123')
    await user.type(screen.getByLabelText('New password'), 'short')
    await user.click(screen.getByRole('button', { name: 'Set password' }))
    expect(screen.getByText('Enter the 6 digits from the SMS.')).toBeInTheDocument()
    expect(screen.getByText('Use 8–128 characters with at least one letter and one digit.')).toBeInTheDocument()
    expect(calls(fetchMock, 'POST', RESET)).toHaveLength(0)
  })

  it('a weak password 422 shows the server text under the password field; OTP_INVALID under the code', async () => {
    const user = userEvent.setup()
    let n = 0
    setup(() =>
      ++n === 1
        ? problem(422, 'VALIDATION_FAILED', {
            errors: [
              {
                field: 'new_password',
                code: 'weak_password',
                message: 'Password is too common.',
              },
            ],
          })
        : problem(422, 'OTP_INVALID', {
            detail: 'The code is wrong, already used, or was not sent for this request.',
          }),
    )
    await toStep2(user)
    await fillStep2(user)
    expect(await screen.findByText('Password is too common.')).toBeInTheDocument()
    expect(screen.getByLabelText('New password')).toHaveAttribute('aria-invalid', 'true')
    await user.click(screen.getByRole('button', { name: 'Set password' }))
    expect(await screen.findByText('The code is wrong, already used, or was not sent for this request.')).toBeInTheDocument()
    expect(screen.getByLabelText('6-digit code')).toHaveAttribute('aria-invalid', 'true')
  })

  it('410 → "This code expired. Request a new one." back at step 1', async () => {
    const user = userEvent.setup()
    setup(() =>
      problem(410, 'OTP_EXPIRED', {
        detail: 'This code has expired. Ask for a new one.',
      }),
    )
    await toStep2(user)
    await fillStep2(user)
    expect(await screen.findByText('This code expired. Request a new one.')).toBeInTheDocument()
    expect(screen.getByText('Step 1 of 2')).toBeInTheDocument()
    expect(screen.getByLabelText('Phone number')).toHaveValue('٠١٠٠٠٠٠٠١٩٩')
  })

  it('429 OTP_ATTEMPTS_EXCEEDED → back to step 1 with "Request a new code" (no countdown)', async () => {
    const user = userEvent.setup()
    setup(() => problem(429, 'OTP_ATTEMPTS_EXCEEDED', {}, { 'Retry-After': '60' }))
    await toStep2(user)
    await fillStep2(user)
    expect(await screen.findByText('Too many wrong codes. Request a new code.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send code' })).toBeEnabled()
  })

  it('429 OTP_LIMIT on step 1 → wait rule with a countdown on the button', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    setup(
      () => undefined,
      () => problem(429, 'OTP_LIMIT', {}, { 'Retry-After': '4' }),
    )
    await user.type(screen.getByLabelText('Phone number'), PHONE)
    await user.click(screen.getByRole('button', { name: 'Send code' }))
    expect(await screen.findByRole('button', { name: 'Wait 4 s' })).toBeDisabled()
    expect(screen.getByText(/Too many codes were asked for this number/)).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(screen.getByRole('button', { name: 'Wait 3 s' })).toBeDisabled()
    await act(() => vi.advanceTimersByTimeAsync(3000))
    expect(screen.getByRole('button', { name: 'Send code' })).toBeEnabled()
  })

  it('"Resend code" waits resend_after seconds, then replaces otp_id and clears the code field', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    let n = 0
    const { fetchMock } = setup(
      () => new Response(null, { status: 204 }),
      () =>
        json(
          {
            otp_id: ++n === 1 ? OTP_1 : OTP_2,
            expires_in: 300,
            resend_after: 3,
          },
          202,
        ),
    )
    await toStep2(user, PHONE)
    expect(screen.getByRole('button', { name: 'Resend code in 3 s' })).toBeDisabled()
    await user.type(screen.getByLabelText('6-digit code'), '111111')
    await act(() => vi.advanceTimersByTimeAsync(3000))
    await user.click(screen.getByRole('button', { name: 'Resend code' }))
    await waitFor(() => expect(calls(fetchMock, 'POST', OTP)).toHaveLength(2))
    expect(await screen.findByText('A new code was requested. Use the newest code.')).toBeInTheDocument()
    expect(screen.getByLabelText('6-digit code')).toHaveValue('')
    await fillStep2(user, '222222')
    await screen.findByTestId('set-password-done')
    expect(bodyOf(calls(fetchMock, 'POST', RESET)[0]!)).toMatchObject({
      otp_id: OTP_2,
      code: '222222',
    })
  })

  it('R4: the phone number never reaches a query/mutation key, a URL, a toast or the console', async () => {
    const user = userEvent.setup()
    const console = spyConsole()
    const toasts = recordToasts()
    const { fetchMock, client } = setup(() => problem(410, 'OTP_EXPIRED'))
    await toStep2(user, PHONE)
    await fillStep2(user)
    await screen.findByText('This code expired. Request a new one.')
    expectNoPhoneLeak(client, fetchMock, toasts.seen, console.lines, [PHONE])
    toasts.unsubscribe()
    console.restore()
  })
})
