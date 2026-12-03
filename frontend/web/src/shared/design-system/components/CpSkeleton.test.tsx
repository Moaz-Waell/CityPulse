import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CpSkeleton } from './CpSkeleton'

describe('CpSkeleton', () => {
  it('is hidden from assistive tech and uses token sizes', () => {
    render(<CpSkeleton className="h-10 w-full" />)
    const el = screen.getByTestId('cp-skeleton')
    expect(el).toHaveAttribute('aria-hidden', 'true')
    expect(el).toHaveClass('h-10', 'bg-surface-sunken')
  })
})
