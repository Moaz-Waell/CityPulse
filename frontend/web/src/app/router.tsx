import { useEffect, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, Outlet, type RouteObject, useLocation } from 'react-router'
import { adminChildren } from '@/pages/admin/adminRoutes'
import { AdminLayout } from '@/pages/admin/AdminLayout'
import { AnalyticsPage } from '@/pages/AnalyticsPage'
import { CivicMapPage } from '@/pages/CivicMapPage'
import { DispatcherConsolePage } from '@/pages/DispatcherConsolePage'
import { DispatcherHistoryPage } from '@/pages/DispatcherHistoryPage'
import { DisputesPage } from '@/pages/DisputesPage'
import { KitPage } from '@/pages/KitPage'
import { LoginPage } from '@/pages/LoginPage'
import { SetPasswordPage } from '@/pages/SetPasswordPage'
import { TriagePage } from '@/pages/TriagePage'
import { UseMobileAppPage } from '@/pages/UseMobileAppPage'
import { restoreSession } from '@/shared/auth/authApi'
import { RequireRole } from '@/shared/auth/RequireRole'
import { CONSOLE_ROLES, homePathFor, PAGE_ROLES, type ConsolePath, USE_MOBILE_APP_PATH } from '@/shared/auth/roles'
import { type Role, useSession } from '@/shared/auth/session'
import { useRouteTheme } from '@/shared/design-system/theme'
import { ConsoleLayout } from './layouts/ConsoleLayout'

const ALL_ROLES: readonly Role[] = ['CITIZEN', 'DISPATCHER', 'WORKER', 'MANAGER']

/**
 * Applies the per-surface theme (dispatcher dark, manager light) on every navigation, and
 * restores a session from sessionStorage once after a reload.
 */
function RootRoute() {
  const { pathname } = useLocation()
  useRouteTheme(pathname)
  useEffect(() => {
    void restoreSession()
  }, [])
  return <Outlet />
}

/** Signed in: the role's landing page; signed out: /login. */
function RoleHome() {
  const status = useSession((s) => s.status)
  const user = useSession((s) => s.user)
  if (status === 'restoring') return null
  return <Navigate to={user ? homePathFor(user.role) : '/login'} replace />
}

function guard(path: ConsolePath, element: ReactNode): RouteObject {
  return {
    path,
    element: (
      <RequireRole roles={PAGE_ROLES[path]} forbidden={<RoleHome />}>
        {element}
      </RequireRole>
    ),
  }
}

/** Console routes, each wrapped by `RequireRole` (P1-03 R5). */
const consoleRoutes: RouteObject[] = [
  guard('/dispatcher', <DispatcherConsolePage />),
  guard('/dispatcher/history', <DispatcherHistoryPage />),
  guard('/civic', <CivicMapPage />),
  guard('/triage', <TriagePage />),
  guard('/disputes', <DisputesPage />),
  guard('/analytics', <AnalyticsPage />),
  { path: '/admin', element: guard('/admin', <AdminLayout />).element, children: adminChildren },
]

/** `/_kit` exists only in dev builds; Vite drops it (and KitPage) from the production bundle. */
if (import.meta.env.DEV) consoleRoutes.push(guard('/_kit', <KitPage />))

export const routes: RouteObject[] = [
  {
    element: <RootRoute />,
    children: [
      { index: true, element: <RoleHome /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/set-password', element: <SetPasswordPage /> },
      {
        path: USE_MOBILE_APP_PATH,
        element: (
          <RequireRole roles={ALL_ROLES}>
            <UseMobileAppPage />
          </RequireRole>
        ),
      },
      {
        // The shell itself is staff-only: CITIZEN / WORKER are sent to /use-mobile-app.
        element: (
          <RequireRole roles={CONSOLE_ROLES} forbidden={<RoleHome />}>
            <ConsoleLayout />
          </RequireRole>
        ),
        children: consoleRoutes,
      },
      { path: '*', element: <RoleHome /> },
    ],
  },
]

export const router = createBrowserRouter(routes)
