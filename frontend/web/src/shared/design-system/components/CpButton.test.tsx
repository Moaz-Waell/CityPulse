import { Plus } from '@phosphor-icons/react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { CpButton, type CpButtonVariant } from './CpButton'

describe('CpButton', () => {
  it.each<CpButtonVariant>(['primary', 'secondary', 'ghost', 'danger', 'emergency'])('renders the %s variant', (variant) => {
    render(<CpButton variant={variant}>Assign crew</CpButton>)
    expect(screen.getByRole('button', { name: 'Assign crew' })).toHaveAttribute('data-variant', variant)
  })

  it('keeps its label while loading (width unchanged) and swaps the icon for a spinner', () => {
    render(
      <CpButton icon={Plus} loading>
        Assign crew
      </CpButton>,
    )
    const button = screen.getByRole('button', { name: 'Assign crew' })
    expect(button).toHaveTextContent('Assign crew')
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(button).toBeDisabled()
    expect(screen.getByTestId('cp-button-spinner')).toBeInTheDocument()
  })

  it('uses 40 px by default and 32 px when dense', () => {
    const { rerender } = render(<CpButton>Go</CpButton>)
    expect(screen.getByRole('button')).toHaveClass('h-10')
    rerender(<CpButton size="dense">Go</CpButton>)
    expect(screen.getByRole('button')).toHaveClass('h-8')
  })

  it('is an outline when danger, filled only on request', () => {
    const { rerender } = render(<CpButton variant="danger">Reject</CpButton>)
    expect(screen.getByRole('button')).toHaveClass('border-danger')
    rerender(
      <CpButton variant="danger" filled>
        Reject
      </CpButton>,
    )
    expect(screen.getByRole('button')).toHaveClass('bg-emergency')
  })

  it('calls onClick', async () => {
    const onClick = vi.fn()
    render(<CpButton onClick={onClick}>Go</CpButton>)
    await userEvent.click(screen.getByRole('button'))
    expect(onClick).toHaveBeenCalledOnce()
  })
})
