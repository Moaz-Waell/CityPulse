import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { type CpColumn, CpDataTable } from './CpDataTable'

interface Row {
  id: string
  name: string
  count: number
}
const rows: Row[] = [
  { id: 'a', name: 'Crew 3', count: 12 },
  { id: 'b', name: 'Crew 7', count: 4 },
]
const columns: CpColumn<Row>[] = [
  { key: 'name', header: 'Crew', cell: (r) => r.name, sortable: true },
  { key: 'count', header: 'Jobs', cell: (r) => r.count, numeric: true, align: 'end' },
]

describe('CpDataTable', () => {
  it('uses 40 px rows by default and 32 px when compact', () => {
    const { rerender, container } = render(<CpDataTable columns={columns} rows={rows} getRowId={(r) => r.id} />)
    container.querySelectorAll('tbody tr').forEach((tr) => expect(tr).toHaveClass('h-10'))
    rerender(<CpDataTable columns={columns} rows={rows} getRowId={(r) => r.id} density="compact" />)
    container.querySelectorAll('tbody tr').forEach((tr) => expect(tr).toHaveClass('h-8'))
  })

  it('has a sticky header and marks the selected row', () => {
    const { container } = render(
      <CpDataTable columns={columns} rows={rows} getRowId={(r) => r.id} selectedId="b" onRowClick={() => {}} />,
    )
    expect(container.querySelector('thead')).toHaveClass('sticky')
    const selected = container.querySelector('[data-row-id="b"]')
    expect(selected).toHaveAttribute('aria-selected', 'true')
    expect(selected).toHaveClass('bg-primary-subtle')
  })

  it('sorts via the header button and exposes aria-sort', async () => {
    const onSortChange = vi.fn()
    render(
      <CpDataTable
        columns={columns}
        rows={rows}
        getRowId={(r) => r.id}
        sort={{ key: 'name', direction: 'asc' }}
        onSortChange={onSortChange}
      />,
    )
    const header = screen.getByRole('columnheader', { name: /Crew/ })
    expect(header).toHaveAttribute('aria-sort', 'ascending')
    await userEvent.click(within(header).getByRole('button'))
    expect(onSortChange).toHaveBeenCalledWith({ key: 'name', direction: 'desc' })
  })

  it('uses tabular numerals for numeric columns', () => {
    render(<CpDataTable columns={columns} rows={rows} getRowId={(r) => r.id} />)
    expect(screen.getByText('12')).toHaveClass('tnum')
  })
})
