import { useEffect } from 'react'
import { create } from 'zustand'

/**
 * Theme switching (DESIGN_SYSTEM §2.3).
 * - `data-theme="light|dark"` on <html> switches the token set in tokens.css.
 * - Dispatcher live console defaults to dark; manager surfaces (civic map, triage, disputes,
 *   analytics, admin) and the login page default to light.
 * - A user override is stored per surface, so toggling /triage never changes /dispatcher.
 */
export type Theme = 'light' | 'dark'
export type Surface = 'dispatcher' | 'manager'

export const DEFAULT_THEME: Readonly<Record<Surface, Theme>> = {
  dispatcher: 'dark',
  manager: 'light',
}

const STORAGE_PREFIX = 'cp.theme.'

export function storageKey(surface: Surface): string {
  return `${STORAGE_PREFIX}${surface}`
}

export function surfaceForPath(pathname: string): Surface {
  return pathname === '/dispatcher' || pathname.startsWith('/dispatcher/') ? 'dispatcher' : 'manager'
}

function isTheme(value: unknown): value is Theme {
  return value === 'light' || value === 'dark'
}

/** localStorage can throw (privacy mode, disabled storage) — never let that break the UI. */
export function readStoredTheme(surface: Surface): Theme | null {
  try {
    const value = window.localStorage.getItem(storageKey(surface))
    return isTheme(value) ? value : null
  } catch {
    return null
  }
}

export function writeStoredTheme(surface: Surface, theme: Theme): void {
  try {
    window.localStorage.setItem(storageKey(surface), theme)
  } catch {
    // Storage unavailable: the choice lasts for this session only.
  }
}

export function resolveTheme(surface: Surface): Theme {
  return readStoredTheme(surface) ?? DEFAULT_THEME[surface]
}

export function applyTheme(theme: Theme, root: HTMLElement = document.documentElement): void {
  root.dataset.theme = theme
}

interface ThemeState {
  surface: Surface
  theme: Theme
  /** Called on navigation: picks the stored or default theme for the new surface. */
  enterSurface: (surface: Surface) => void
  setTheme: (theme: Theme) => void
  toggle: () => void
}

export const useThemeStore = create<ThemeState>()((set, get) => ({
  surface: 'manager',
  theme: DEFAULT_THEME.manager,
  enterSurface: (surface) => set({ surface, theme: resolveTheme(surface) }),
  setTheme: (theme) => {
    writeStoredTheme(get().surface, theme)
    set({ theme })
  },
  toggle: () => get().setTheme(get().theme === 'dark' ? 'light' : 'dark'),
}))

/** Keeps <html data-theme> in sync with the current route's surface. Use once, inside the router. */
export function useRouteTheme(pathname: string): void {
  const enterSurface = useThemeStore((s) => s.enterSurface)
  const theme = useThemeStore((s) => s.theme)
  const surface = surfaceForPath(pathname)

  useEffect(() => {
    enterSurface(surface)
  }, [enterSurface, surface])

  useEffect(() => {
    applyTheme(theme)
  }, [theme])
}
