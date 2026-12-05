import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CpKpiTile } from './CpKpiTile'

describe('CpKpiTile', () => {
  it('renders label, value with tabular numerals and unit', () => {
    render(<CpKpiTile label="Median response" value="14.2" unit="min" />)
    expect(screen.getByText('Median response')).toBeInTheDocument()
    expect(screen.getByTestId('kpi-value')).toHaveClass('tnum')
    expect(screen.getByText('min')).toBeInTheDocument()
  })

  it('colours the delta success or warning, never red', () => {
    const { rerender } = render(<CpKpiTile label="x" value="1" delta={{ text: '−2', favourable: true }} />)
    expect(screen.getByText('−2')).toHaveClass('text-success')
    rerender(<CpKpiTile label="x" value="1" delta={{ text: '+5', favourable: false }} />)
    expect(screen.getByText('+5')).toHaveClass('text-warning')
    expect(screen.getByText('+5').className).not.toMatch(/emergency|danger/)
  })
})
