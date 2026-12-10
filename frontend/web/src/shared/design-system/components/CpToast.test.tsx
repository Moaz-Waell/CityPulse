import { act, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CpToaster, toast, TOAST_DURATION_MS, useToastStore } from './CpToast'

afterEach(() => {
  vi.useRealTimers()
  act(() => useToastStore.getState().dismiss())
})

describe('CpToast', () => {
  it('shows one toast at a time (a new one replaces the current)', () => {
    render(<CpToaster />)
    act(() => toast({ tone: 'success', title: 'Crew assigned' }))
    act(() => toast({ tone: 'info', title: 'Ticket triaged' }))
    expect(screen.queryByText('Crew assigned')).toBeNull()
    expect(screen.getByText('Ticket triaged')).toBeInTheDocument()
  })

  it('auto-dismisses after 4 s, but never for emergency toasts', () => {
    vi.useFakeTimers()
    render(<CpToaster />)
    act(() => toast({ tone: 'success', title: 'Saved' }))
    act(() => vi.advanceTimersByTime(TOAST_DURATION_MS + 500))
    expect(useToastStore.getState().current).toBeNull()

    act(() => toast({ tone: 'emergency', title: 'New SOS alert' }))
    act(() => vi.advanceTimersByTime(TOAST_DURATION_MS * 10))
    expect(useToastStore.getState().current?.title).toBe('New SOS alert')
  })
})

describe('CpToast action (P5-05)', () => {
  it('renders an optional action button that runs its handler and closes the toast', async () => {
    const onClick = vi.fn()
    render(<CpToaster />)
    act(() => toast({ tone: 'info', title: 'New dispute on CP-7C3F4C6C', action: { label: 'Review', onClick } }))
    const button = screen.getByRole('button', { name: 'Review' })
    act(() => button.click())
    expect(onClick).toHaveBeenCalledTimes(1)
    expect(useToastStore.getState().current).toBeNull()
  })

  it('shows no action button when none is given', () => {
    render(<CpToaster />)
    act(() => toast({ tone: 'success', title: 'Saved' }))
    expect(screen.getAllByRole('button')).toHaveLength(1) // close only
  })
})
