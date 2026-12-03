import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { CpDialog } from './CpDialog'

describe('CpDialog', () => {
  it('renders an accessible dialog with title, description and footer', () => {
    render(
      <CpDialog open onOpenChange={() => {}} title="Reject this ticket?" description="The reporter is notified." footer={<button>Reject</button>} />,
    )
    const dialog = screen.getByRole('dialog', { name: 'Reject this ticket?' })
    expect(dialog).toHaveAccessibleDescription('The reporter is notified.')
    expect(screen.getByRole('button', { name: 'Reject' })).toBeInTheDocument()
  })

  it('closes on Escape and on the close button', async () => {
    const onOpenChange = vi.fn()
    render(<CpDialog open onOpenChange={onOpenChange} title="Confirm" />)
    await userEvent.keyboard('{Escape}')
    expect(onOpenChange).toHaveBeenCalledWith(false)
    await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(onOpenChange).toHaveBeenCalledTimes(2)
  })

  it('renders nothing when closed', () => {
    render(<CpDialog open={false} onOpenChange={() => {}} title="Hidden" />)
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
