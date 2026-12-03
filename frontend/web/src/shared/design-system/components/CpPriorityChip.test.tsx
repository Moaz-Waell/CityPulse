import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CpPriorityChip } from './CpPriorityChip'

describe('CpPriorityChip', () => {
  it.each(['P1', 'P2', 'P3'] as const)('%s uses its priority tokens', (p) => {
    render(<CpPriorityChip priority={p} />)
    const chip = screen.getByText(p)
    expect(chip.style.backgroundColor).toBe(`var(--cp-status-priority-${p.toLowerCase()}-bg)`)
    expect(chip).toHaveClass('tnum')
  })
})
