/**
 * Admin sub-navigation (architecture §21.3). One entry per sub-page, in display order; `path` is
 * relative to `/admin` and matches a child in `adminRoutes.tsx`. P6-06 appends `crews`, `staff`.
 */
export interface AdminNavItem {
  path: string
  labelKey: string
}

export const ADMIN_NAV: readonly AdminNavItem[] = [
  { path: 'departments', labelKey: 'admin.nav.departments' },
  { path: 'categories', labelKey: 'admin.nav.categories' },
  { path: 'zones', labelKey: 'admin.nav.zones' },
  { path: 'crews', labelKey: 'admin.nav.crews' },
  { path: 'staff', labelKey: 'admin.nav.staff' },
]
