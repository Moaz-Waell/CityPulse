import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CpBranchTag } from './CpBranchTag'

describe('CpBranchTag', () => {
  it.each([
    ['POLICE', 'Police', '--cp-branch-police'],
    ['AMBULANCE', 'Ambulance', '--cp-branch-ambulance'],
    ['FIRE', 'Firefighters', '--cp-branch-fire'],
    ['UNCLASSIFIED', 'Unclassified', '--cp-branch-unclassified'],
  ] as const)('%s → %s with icon and solid branch colour', (branch, label, token) => {
    render(<CpBranchTag branch={branch} />)
    const tag = screen.getByText(label).closest<HTMLElement>('[data-branch]')!
    expect(tag.querySelector('svg')).not.toBeNull()
    expect(tag.style.backgroundColor).toBe(`var(${token})`)
  })
})
