import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readStoredTheme, storageKey, surfaceForPath, useRouteTheme, useThemeStore } from './theme'

afterEach(() => vi.restoreAllMocks())

describe('theme', () => {
  it('maps routes to surfaces', () => {
    expect(surfaceForPath('/dispatcher')).toBe('dispatcher')
    for (const p of ['/civic', '/triage', '/disputes', '/analytics', '/admin', '/login', '/_kit']) {
      expect(surfaceForPath(p)).toBe('manager')
    }
  })

  it('opens /dispatcher dark and /triage light by default', () => {
    const { rerender } = renderHook(({ path }) => useRouteTheme(path), { initialProps: { path: '/dispatcher' } })
    expect(document.documentElement.dataset.theme).toBe('dark')
    rerender({ path: '/triage' })
    expect(document.documentElement.dataset.theme).toBe('light')
  })

  it('persists a toggle per surface (toggling /triage does not change /dispatcher)', () => {
    const { rerender } = renderHook(({ path }) => useRouteTheme(path), { initialProps: { path: '/triage' } })
    act(() => useThemeStore.getState().toggle())
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(storageKey('manager'))).toBe('dark')
    rerender({ path: '/dispatcher' })
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(storageKey('dispatcher'))).toBeNull()
    // "reload": a fresh visit to /triage reads the stored choice
    rerender({ path: '/analytics' })
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('survives a throwing localStorage', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('SecurityError')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('SecurityError')
    })
    expect(readStoredTheme('manager')).toBeNull()
    const { rerender } = renderHook(({ path }) => useRouteTheme(path), { initialProps: { path: '/triage' } })
    expect(() => act(() => useThemeStore.getState().toggle())).not.toThrow()
    rerender({ path: '/triage' })
    expect(document.documentElement.dataset.theme).toBe('dark')
  })
})
