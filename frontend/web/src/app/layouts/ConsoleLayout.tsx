import {
  ChartBar,
  ClockCounterClockwise,
  Gear,
  type Icon,
  ListChecks,
  MapTrifold,
  Moon,
  Scales,
  SignOut,
  Siren,
  SquaresFour,
  Sun,
  UserCircle,
} from '@phosphor-icons/react'
import { useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { useTranslation } from 'react-i18next'
import { DisputesNavBadge } from '@/features/disputes-review'
import { logout } from '@/shared/auth/authApi'
import { canOpen, type ConsolePath } from '@/shared/auth/roles'
import { useSession } from '@/shared/auth/session'
import { cn, useThemeStore } from '@/shared/design-system'

interface NavItem {
  to: ConsolePath
  labelKey: string
  icon: Icon
}

const NAV: NavItem[] = [
  { to: '/dispatcher', labelKey: 'nav.dispatcher', icon: Siren },
  { to: '/dispatcher/history', labelKey: 'nav.sosHistory', icon: ClockCounterClockwise },
  { to: '/civic', labelKey: 'nav.civic', icon: MapTrifold },
  { to: '/triage', labelKey: 'nav.triage', icon: ListChecks },
  { to: '/disputes', labelKey: 'nav.disputes', icon: Scales },
  { to: '/analytics', labelKey: 'nav.analytics', icon: ChartBar },
  { to: '/admin', labelKey: 'nav.admin', icon: Gear },
]

if (import.meta.env.DEV) NAV.push({ to: '/_kit', labelKey: 'nav.kit', icon: SquaresFour })

/**
 * Console shell: one header row (brand, the pages this role may open, theme toggle, user name,
 * sign out) above the page.
 */
export function ConsoleLayout() {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  const toggle = useThemeStore((s) => s.toggle)
  const user = useSession((s) => s.user)
  const [signingOut, setSigningOut] = useState(false)
  const ThemeIcon = theme === 'dark' ? Sun : Moon
  const items = user ? NAV.filter((item) => canOpen(user.role, item.to)) : []

  return (
    <div className="flex h-dvh flex-col bg-bg text-text">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:p-2">
        {t('app.skipToContent')}
      </a>
      <header className="flex h-12 shrink-0 items-center gap-6 border-b border-border bg-surface px-4">
        <span className="text-label text-text">
          {t('app.name')} <span className="text-text-muted">{t('app.console')}</span>
        </span>
        <nav aria-label={t('app.console')} className="flex flex-1 items-center gap-1">
          {items.map(({ to, labelKey, icon: IconCmp }) => (
            <NavLink
              key={to}
              to={to}
              // `end`: /dispatcher must not look active on /dispatcher/history.
              end
              className={({ isActive }) =>
                cn(
                  'inline-flex h-8 items-center gap-2 rounded-sm px-3 text-label transition-colors duration-fast',
                  isActive ? 'bg-primary-subtle text-primary' : 'text-text-muted hover:bg-surface-sunken hover:text-text',
                )
              }
            >
              {({ isActive }) => (
                <>
                  <IconCmp size={16} weight={isActive ? 'fill' : 'regular'} aria-hidden />
                  {t(labelKey)}
                  {/* R7 (D-M3-31): open-dispute count, polled for a MANAGER only; remounted per user. */}
                  {to === '/disputes' && user?.role === 'MANAGER' ? <DisputesNavBadge key={user.id} enabled /> : null}
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <button
          type="button"
          onClick={toggle}
          aria-label={t('theme.toggle')}
          title={t(theme === 'dark' ? 'theme.toLight' : 'theme.toDark')}
          data-testid="theme-toggle"
          className="inline-flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-surface-sunken hover:text-text"
        >
          <ThemeIcon size={18} aria-hidden />
        </button>
        {user ? (
          <span className="inline-flex items-center gap-2 text-label text-text" data-testid="console-user">
            <UserCircle size={18} className="text-text-muted" aria-hidden />
            {user.fullName}
          </span>
        ) : null}
        <button
          type="button"
          disabled={signingOut}
          onClick={() => {
            setSigningOut(true)
            void logout()
          }}
          className="inline-flex h-8 items-center gap-2 rounded-sm px-3 text-label text-text-muted hover:bg-surface-sunken hover:text-text disabled:opacity-60"
        >
          <SignOut size={16} aria-hidden />
          {t('auth.logout')}
        </button>
      </header>
      <main id="main" className="flex min-h-0 flex-1 flex-col">
        <Outlet />
      </main>
    </div>
  )
}
