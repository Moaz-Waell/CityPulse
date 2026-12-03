import {
  ChartBar,
  Gear,
  type Icon,
  ListChecks,
  MapTrifold,
  Moon,
  Scales,
  Siren,
  SquaresFour,
  Sun,
} from '@phosphor-icons/react'
import { NavLink, Outlet } from 'react-router'
import { useTranslation } from 'react-i18next'
import { cn, useThemeStore } from '@/shared/design-system'

interface NavItem {
  to: string
  labelKey: string
  icon: Icon
}

const NAV: NavItem[] = [
  { to: '/dispatcher', labelKey: 'nav.dispatcher', icon: Siren },
  { to: '/civic', labelKey: 'nav.civic', icon: MapTrifold },
  { to: '/triage', labelKey: 'nav.triage', icon: ListChecks },
  { to: '/disputes', labelKey: 'nav.disputes', icon: Scales },
  { to: '/analytics', labelKey: 'nav.analytics', icon: ChartBar },
  { to: '/admin', labelKey: 'nav.admin', icon: Gear },
]

if (import.meta.env.DEV) NAV.push({ to: '/_kit', labelKey: 'nav.kit', icon: SquaresFour })

/** Console shell: one header row (brand, navigation, theme toggle) above the page. */
export function ConsoleLayout() {
  const { t } = useTranslation()
  const theme = useThemeStore((s) => s.theme)
  const toggle = useThemeStore((s) => s.toggle)
  const ThemeIcon = theme === 'dark' ? Sun : Moon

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
          {NAV.map(({ to, labelKey, icon: IconCmp }) => (
            <NavLink
              key={to}
              to={to}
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
      </header>
      <main id="main" className="flex min-h-0 flex-1 flex-col">
        <Outlet />
      </main>
    </div>
  )
}
