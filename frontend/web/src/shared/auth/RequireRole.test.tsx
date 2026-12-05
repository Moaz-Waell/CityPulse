import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it } from 'vitest'
import { RequireRole } from './RequireRole'
import { useSession } from './session'

afterEach(() => useSession.getState().clear())

function renderAt(path: string) {
  const router = createMemoryRouter(
    [
      { path: '/login', element: <p>Login page</p> },
      {
        path: '/dispatcher',
        element: (
          <RequireRole roles={['DISPATCHER']} forbidden={<p>Not allowed</p>}>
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
    useSession.getState().setSession('t', { id: 'u', role: 'DISPATCHER', kycStatus: 'VERIFIED' })
    renderAt('/dispatcher')
    expect(screen.getByText('Console')).toBeInTheDocument()
  })

  it('renders the forbidden fallback for a wrong role', () => {
    useSession.getState().setSession('t', { id: 'u', role: 'MANAGER', kycStatus: 'VERIFIED' })
    renderAt('/dispatcher')
    expect(screen.getByText('Not allowed')).toBeInTheDocument()
  })
})
