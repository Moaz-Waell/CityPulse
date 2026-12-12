import { Navigate, type RouteObject } from 'react-router'
import { CategoriesPage } from './CategoriesPage'
import { DepartmentsPage } from './DepartmentsPage'
import { ZonesPage } from './ZonesPage'
import { CrewsPage } from './CrewsPage'
import { StaffPage } from './StaffPage'

/**
 * Children of the guarded `/admin` route (`AdminLayout` + MANAGER guard in `app/router.tsx`).
 * One line per sub-page; P6-06 appends `crews` and `staff`.
 */
export const adminChildren: RouteObject[] = [
  { index: true, element: <Navigate to="departments" replace /> },
  { path: 'departments', element: <DepartmentsPage /> },
  { path: 'categories', element: <CategoriesPage /> },
  { path: 'zones', element: <ZonesPage /> },
  { path: 'crews', element: <CrewsPage /> },
  { path: 'staff', element: <StaffPage /> },
]
