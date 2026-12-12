import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { type CpBarRow, CpBarChart } from './CpBarChart'

const row = (n: number, value: number, marker?: number): CpBarRow => ({
  id: String(n),
  label: `Crew ${n}`,
  value,
  valueText: `${value} min`,
  marker,
  srLabel: `Crew ${n}: median ${value} minutes`,
})

const labels = {
  emptyTitle: 'No resolved repairs in this period',
  showAll: (count: number) => `Show all (${count})`,
  showFewer: 'Show fewer',
}

const bars = () => screen.getAllByTestId('cp-bar-row')

describe('CpBarChart (DESIGN_SYSTEM §6)', () => {
  it('draws one row per item: start-aligned label, p50 bar scaled to the largest value, p90 tick, value with unit', () => {
    render(<CpBarChart rows={[row(1, 60, 90), row(2, 30, 45)]} {...labels} />)
    const [first, second] = bars()
    expect(within(first!).getByText('Crew 1')).toBeInTheDocument()
    expect(within(first!).getByText('60 min')).toHaveClass('tnum')
    // Scale = the largest of all values and markers (90), so ticks never overflow.
    expect(within(first!).getByTestId('cp-bar')).toHaveStyle({ inlineSize: '66.667%' })
    expect(within(first!).getByTestId('cp-bar-marker')).toHaveStyle({ insetInlineStart: '100%' })
    expect(within(second!).getByTestId('cp-bar')).toHaveStyle({ inlineSize: '33.333%' })
    expect(within(second!).getByTestId('cp-bar-marker')).toHaveStyle({ insetInlineStart: '50%' })
    expect(first).toHaveAccessibleName('Crew 1: median 60 minutes')
  })

  it('uses logical properties only, so the bars grow from the start edge in RTL too', () => {
    render(
      <div dir="rtl">
        <CpBarChart rows={[row(1, 40, 80)]} {...labels} />
      </div>,
    )
    const bar = screen.getByTestId('cp-bar')
    const style = bar.getAttribute('style') ?? ''
    expect(style).toContain('inline-size: 50%')
    expect(style).not.toMatch(/\b(left|right|width)\b/)
    const marker = screen.getByTestId('cp-bar-marker').getAttribute('style') ?? ''
    expect(marker).toContain('inset-inline-start: 100%')
    expect(marker).not.toMatch(/\b(left|right)\b/)
  })

  it('colours a bar with the row colour (category colours) and defaults to primary', () => {
    render(<CpBarChart rows={[{ ...row(1, 10), color: 'var(--cp-cat-roads)' }, row(2, 5)]} {...labels} />)
    const [first, second] = screen.getAllByTestId('cp-bar')
    expect(first!.getAttribute('style')).toContain('background-color: var(--cp-cat-roads)')
    expect(second).toHaveClass('bg-primary')
  })

  it('shows 20 rows, then "Show all" expands and "Show fewer" collapses', async () => {
    const many = Array.from({ length: 23 }, (_, i) => row(i + 1, 100 - i))
    render(<CpBarChart rows={many} {...labels} />)
    expect(bars()).toHaveLength(20)
    await userEvent.click(screen.getByRole('button', { name: 'Show all (23)' }))
    expect(bars()).toHaveLength(23)
    await userEvent.click(screen.getByRole('button', { name: 'Show fewer' }))
    expect(bars()).toHaveLength(20)
  })

  it('no "Show all" for 20 rows or fewer; no marker when a row has none', () => {
    render(<CpBarChart rows={[row(1, 10)]} {...labels} />)
    expect(screen.queryByRole('button')).toBeNull()
    expect(screen.queryByTestId('cp-bar-marker')).toBeNull()
  })

  it('empty → CpEmptyState with the given text', () => {
    render(<CpBarChart rows={[]} {...labels} emptyHelp="Choose a longer period." />)
    expect(screen.getByText('No resolved repairs in this period')).toBeInTheDocument()
    expect(screen.getByText('Choose a longer period.')).toBeInTheDocument()
    expect(screen.queryByTestId('cp-bar-row')).toBeNull()
  })

  it('all-zero values draw empty bars instead of dividing by zero', () => {
    render(<CpBarChart rows={[row(1, 0, 0)]} {...labels} />)
    expect(screen.getByTestId('cp-bar')).toHaveStyle({ inlineSize: '0%' })
  })
})
