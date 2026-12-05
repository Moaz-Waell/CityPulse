import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'
import { RequireRole } from './RequireRole'
import { type Role, useSession } from './session'

afterEach(() => useSession.getState().clear())

const signIn = (role: Role) =>
  useSession.getState().setSession({
    accessToken: 't',
    refreshToken: 'r',
    user: { id: 'u', fullName: 'Test User', role, kycStatus: 'VERIFIED' },
  })

function renderAt(path: string) {
  const router = createMemoryRouter(
    [
      { path: '/login', element: <p>Login page</p> },
      {
        path: '/dispatcher',
        element: (
          <RequireRole roles={['DISPATCHER']} forbidden={<p>Not allowed</p>} pending={<p>Restoring</p>}>
            <p>Console</p>
          </RequireRole>
        ),
      },
    ],
    { initialEntries: [path] },
  )
  render(<RouterProvider router={router} />)
  return router
}

describe('RequireRole', () => {
  it('redirects to /login without a session', () => {
    const router = renderAt('/dispatcher')
    expect(screen.getByText('Login page')).toBeInTheDocument()
    expect(router.state.location.state).toEqual({ from: '/dispatcher' })
  })

  it('renders children for an allowed role', () => {
    signIn('DISPATCHER')
    renderAt('/dispatcher')
    expect(screen.getByText('Console')).toBeInTheDocument()
  })

  it('blocks a wrong role with the forbidden fallback', () => {
    signIn('MANAGER')
    renderAt('/dispatcher')
    expect(screen.getByText('Not allowed')).toBeInTheDocument()
    expect(screen.queryByText('Console')).not.toBeInTheDocument()
  })

  it('waits (no redirect) while a reloaded tab restores its session', () => {
    useSession.setState({ status: 'restoring', user: null, accessToken: null })
    const router = renderAt('/dispatcher')
    expect(screen.getByText('Restoring')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/dispatcher')
  })
})
