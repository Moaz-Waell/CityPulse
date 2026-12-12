import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'
import { setLanguage } from '@/shared/i18n'
import { SetPasswordPage } from './SetPasswordPage'

afterEach(() => setLanguage('en'))

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SetPasswordPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )

describe('SetPasswordPage', () => {
  it('login surface: title, help, step 1 phone field, back link', () => {
    renderPage()
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Set or reset your password',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('Step 1 of 2')).toBeInTheDocument()
    expect(screen.getByLabelText('Phone number')).toHaveAttribute('dir', 'ltr')
    expect(screen.getByRole('link', { name: 'Back to sign in' })).toHaveAttribute('href', '/login')
  })

  it('opens in the saved language (Arabic, RTL)', () => {
    setLanguage('ar')
    renderPage()
    expect(document.documentElement.dir).toBe('rtl')
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'تعيين كلمة المرور أو إعادة تعيينها',
      }),
    ).toBeInTheDocument()
  })
})
