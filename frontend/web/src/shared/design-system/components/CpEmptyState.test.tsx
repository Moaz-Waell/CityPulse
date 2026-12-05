import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CpButton } from './CpButton'
import { CpEmptyState } from './CpEmptyState'

describe('CpEmptyState', () => {
  it('renders icon, title, help and one action', () => {
    const { container } = render(
      <CpEmptyState title="No open disputes" help="Disputed repairs appear here." action={<CpButton>Refresh</CpButton>} />,
    )
    expect(screen.getByText('No open disputes')).toBeInTheDocument()
    expect(screen.getByText('Disputed repairs appear here.')).toBeInTheDocument()
    expect(screen.getAllByRole('button')).toHaveLength(1)
    expect(container.querySelector('svg')).not.toBeNull()
  })
})
