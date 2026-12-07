import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { CpErrorState } from './CpErrorState'

describe('CpErrorState', () => {
  it('shows the title and detail as an alert, without a retry button by default', () => {
    render(<CpErrorState title="Service unavailable" description="The civic service is not answering." />)
    expect(screen.getByRole('alert')).toHaveTextContent('Service unavailable')
    expect(screen.getByText('The civic service is not answering.')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('offers "Try again" only when onRetry is given', async () => {
    const onRetry = vi.fn()
    render(<CpErrorState title="Network error" onRetry={onRetry} />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })
})
