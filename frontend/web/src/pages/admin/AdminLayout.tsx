import { useTranslation } from 'react-i18next'
import { NavLink, Outlet } from 'react-router'
import { cn } from '@/shared/design-system'
import { PageHeader } from '../PageHeader'
import { ADMIN_NAV } from './adminNav'

/**
 * `/admin/*` (R1): page header, sub-navigation (tab-looking links from `ADMIN_NAV`, the current
 * one marked with `aria-current="page"`), then the sub-page. Manager surface = light theme.
 */
export function AdminLayout() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <PageHeader title={t('admin.title')} />
      <nav aria-label={t('admin.nav.label')} className="border-b border-border px-6">
        <ul className="flex gap-1">
          {ADMIN_NAV.map((item) => (
            <li key={item.path}>
              <NavLink
                to={item.path}
                className={({ isActive }) =>
                  cn(
                    'inline-flex h-10 items-center border-b-2 px-3 text-label transition-colors duration-fast',
                    'focus-visible:focus-ring',
                    isActive ? 'border-primary text-primary' : 'border-transparent text-text-muted hover:text-text',
                  )
                }
              >
                {t(item.labelKey)}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="min-h-0 flex-1 overflow-auto p-6">
        <Outlet />
      </div>
    </div>
  )
}
