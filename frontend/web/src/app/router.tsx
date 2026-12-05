import { createBrowserRouter, Navigate, Outlet, type RouteObject, useLocation } from 'react-router'
import { AdminPage } from '@/pages/AdminPage'
import { AnalyticsPage } from '@/pages/AnalyticsPage'
import { CivicMapPage } from '@/pages/CivicMapPage'
import { DispatcherConsolePage } from '@/pages/DispatcherConsolePage'
import { DisputesPage } from '@/pages/DisputesPage'
import { KitPage } from '@/pages/KitPage'
import { LoginPage } from '@/pages/LoginPage'
import { TriagePage } from '@/pages/TriagePage'
import { useRouteTheme } from '@/shared/design-system/theme'
import { ConsoleLayout } from './layouts/ConsoleLayout'

/** Applies the per-surface theme (dispatcher dark, manager light) on every navigation. */
function RootRoute() {
  const { pathname } = useLocation()
  useRouteTheme(pathname)
  return <Outlet />
}

/**
 * Console routes. Role guards (`RequireRole` from shared/auth: DISPATCHER for /dispatcher,
 * MANAGER for the manager pages) are wrapped around these once real sign-in lands in P1-03.
 */
const consoleRoutes: RouteObject[] = [
  { path: '/dispatcher', element: <DispatcherConsolePage /> },
  { path: '/civic', element: <CivicMapPage /> },
  { path: '/triage', element: <TriagePage /> },
  { path: '/disputes', element: <DisputesPage /> },
  { path: '/analytics', element: <AnalyticsPage /> },
  { path: '/admin', element: <AdminPage /> },
]

/** `/_kit` exists only in dev builds; Vite drops it (and KitPage) from the production bundle. */
if (import.meta.env.DEV) consoleRoutes.push({ path: '/_kit', element: <KitPage /> })

export const routes: RouteObject[] = [
  {
    element: <RootRoute />,
    children: [
      { index: true, element: <Navigate to="/login" replace /> },
      { path: '/login', element: <LoginPage /> },
      { element: <ConsoleLayout />, children: consoleRoutes },
      { path: '*', element: <Navigate to="/login" replace /> },
    ],
  },
]

export const router = createBrowserRouter(routes)
