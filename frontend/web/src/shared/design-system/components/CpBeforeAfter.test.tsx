import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { CpBeforeAfter, type CpBeforeAfterPane } from './CpBeforeAfter'

const photo = (id: string, time: string | null = '2026-12-10T13:47:33Z') => ({
  id,
  url: `https://storage.test/${id}.jpg?X-Amz-Signature=secret`,
  time,
})

const panes = (over: Partial<Record<'before' | 'after' | 'dispute', CpBeforeAfterPane['photos']>> = {}): CpBeforeAfterPane[] => [
  { key: 'before', label: 'Before', photos: over.before ?? [photo('b1'), photo('b2')] },
  { key: 'after', label: 'After (crew)', photos: over.after ?? [photo('a1')] },
  { key: 'dispute', label: "Citizen's photo", photos: over.dispute ?? [photo('d1')], disputed: true },
]

const texts = {
  missing: 'Photo not available',
  alt: (pane: string, n: number) => `${pane} photo ${n}`,
  open: (pane: string, n: number) => `Open ${pane} photo ${n}`,
}

describe('CpBeforeAfter (DESIGN_SYSTEM §6, web disputes variant)', () => {
  it('renders 3 labelled panes with the first photo large and the rest as thumbnails', () => {
    render(<CpBeforeAfter panes={panes()} {...texts} />)
    const before = screen.getByTestId('cp-before-after-pane-before')
    expect(within(before).getByText('Before')).toBeInTheDocument()
    expect(within(before).getAllByRole('img')).toHaveLength(2)
    expect(screen.getByTestId('cp-before-after-pane-after')).toBeInTheDocument()
    expect(screen.getByTestId('cp-before-after-pane-dispute')).toHaveAttribute('data-disputed', 'true')
    expect(screen.getByTestId('cp-before-after')).toHaveAttribute('data-panes', '3')
  })

  it('renders 2 panes too', () => {
    render(<CpBeforeAfter panes={panes().slice(0, 2)} {...texts} />)
    expect(screen.getByTestId('cp-before-after')).toHaveAttribute('data-panes', '2')
  })

  it('shows "Photo not available" for a pane without a photo (no broken image)', () => {
    render(<CpBeforeAfter panes={panes({ dispute: [] })} {...texts} />)
    const dispute = screen.getByTestId('cp-before-after-pane-dispute')
    expect(within(dispute).getByText('Photo not available')).toBeInTheDocument()
    expect(within(dispute).queryByRole('img')).toBeNull()
  })

  it('asks for one refetch on the first image error, then shows the fallback', () => {
    const onImageError = vi.fn(() => true)
    render(<CpBeforeAfter panes={panes()} {...texts} onImageError={onImageError} />)
    fireEvent.error(screen.getByAltText('After (crew) photo 1'))
    expect(onImageError).toHaveBeenCalledTimes(1)
    // Still failing (e.g. the refetched URL is also gone): no second refetch, fallback instead.
    fireEvent.error(screen.getByAltText('After (crew) photo 1'))
    expect(onImageError).toHaveBeenCalledTimes(1)
    const after = screen.getByTestId('cp-before-after-pane-after')
    expect(within(after).getByText('Photo not available')).toBeInTheDocument()
  })

  it('shows the fallback at once when the caller does not refetch (returns false)', () => {
    const onImageError = vi.fn(() => false)
    render(<CpBeforeAfter panes={panes()} {...texts} onImageError={onImageError} />)
    fireEvent.error(screen.getByAltText('Before photo 1'))
    expect(onImageError).toHaveBeenCalledTimes(1)
    const before = screen.getByTestId('cp-before-after-pane-before')
    expect(within(before).getByText('Photo not available')).toBeInTheDocument()
  })

  it('never shows a presigned URL as text, title or aria label', () => {
    const { container } = render(<CpBeforeAfter panes={panes()} {...texts} />)
    expect(container.textContent).not.toContain('X-Amz')
    for (const el of container.querySelectorAll('[title],[aria-label]')) {
      expect(`${el.getAttribute('title')}${el.getAttribute('aria-label')}`).not.toContain('storage.test')
    }
  })

  it('opens a photo full size and closes on Esc', async () => {
    const user = userEvent.setup()
    render(<CpBeforeAfter panes={panes()} {...texts} />)
    await user.click(screen.getByRole('button', { name: "Open Citizen's photo photo 1" }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByAltText("Citizen's photo photo 1")).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
  })
})
