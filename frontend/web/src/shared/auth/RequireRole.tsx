import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { hasRole, type Role, useSession } from './session'

interface RequireRoleProps {
  roles: readonly Role[]
  children: ReactNode
  /** Rendered when signed in with the wrong role (403). */
  forbidden?: ReactNode
  /** Rendered while a reloaded tab restores its session (no redirect yet). */
  pending?: ReactNode
  loginPath?: string
}

/**
 * Route guard: restoring → `pending`; no session → login (keeps the target in `state.from`);
 * wrong role → `forbidden`.
 */
export function RequireRole({ roles, children, forbidden = null, pending = null, loginPath = '/login' }: RequireRoleProps) {
  const status = useSession((s) => s.status)
  const user = useSession((s) => s.user)
  const location = useLocation()
  if (status === 'restoring') return <>{pending}</>
  if (!user) return <Navigate to={loginPath} replace state={{ from: location.pathname }} />
  if (!hasRole(user, roles)) return <>{forbidden}</>
  return <>{children}</>
}
