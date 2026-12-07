import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { CpDrawer } from './CpDrawer'

describe('CpDrawer', () => {
  it('opens on the inline-end edge with title and content', () => {
    render(
      <CpDrawer open onOpenChange={() => {}} title="Alert 4f9e2c17">
        <p>Details</p>
      </CpDrawer>,
    )
    const drawer = screen.getByRole('dialog', { name: 'Alert 4f9e2c17' })
    expect(drawer).toHaveClass('inset-e-0', 'max-w-drawer')
    // Above sticky table headers (z-10) and map controls; below toasts (z-50). Found in the P3-04 live check.
    expect(drawer).toHaveClass('z-40')
    expect(screen.getByText('Details')).toBeInTheDocument()
  })

  it('closes with the close button', async () => {
    const onOpenChange = vi.fn()
    render(<CpDrawer open onOpenChange={onOpenChange} title="Alert" />)
    await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })
})
