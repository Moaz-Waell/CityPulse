import { describe, expect, it } from 'vitest'
import { findViolations, isArbitraryValueClass } from './guard'

// Every source file under src/, loaded as raw text by Vite (no Node APIs needed).
const SOURCES = import.meta.glob<string>('/src/**/*.{ts,tsx,css}', { query: '?raw', import: 'default', eager: true })
const EXCLUDED = ['/src/shared/design-system/tokens.css', '/src/shared/api/generated/', '/src/shared/design-system/guard.test.ts']

// Built at runtime so this file never contains the literal it tests.
const HASH = String.fromCharCode(35)
const AC3_SAMPLE = `text-[${HASH}ff0000]`

describe('token guard rules', () => {
  it.each([AC3_SAMPLE, 'w-[320px]', 'p-[13px]', 'bg-[var(--cp-bg)]', 'hover:bg-[red]', 'w-(--cp-space-4)', '[mask-type:luminance]'])(
    'rejects arbitrary value %s',
    (cls) => expect(isArbitraryValueClass(cls)).toBe(true),
  )

  it.each([
    'data-[state=open]:opacity-100',
    'aria-[expanded=true]:bg-surface-sunken',
    'group-data-[side=left]:border-e',
    'peer-data-[checked]:text-primary',
    'supports-[display:grid]:grid',
    '[&>svg]:shrink-0',
    'w-rail',
    'h-10',
    'bg-primary',
    'inset-0',
  ])('allows %s', (cls) => expect(isArbitraryValueClass(cls)).toBe(false))

  it(`flags the AC3 sample ${AC3_SAMPLE} in a className as both raw hex and arbitrary value`, () => {
    const kinds = findViolations(`<p className="${AC3_SAMPLE}" />`).map((v) => v.kind)
    expect(kinds).toEqual(expect.arrayContaining(['raw-hex', 'arbitrary-value']))
  })

  it('ignores array indexing and plain strings in code', () => {
    expect(findViolations("const a = items[0]; const s = 'Ticket 7b1c'; const q = '[data-row-id]'")).toEqual([])
  })
})

describe('src/ has no raw hex and no Tailwind arbitrary values (AC3, AC8)', () => {
  const files = Object.keys(SOURCES).filter((f) => !EXCLUDED.some((ex) => f.startsWith(ex)))

  it('finds source files to scan', () => expect(files.length).toBeGreaterThan(20))

  it.each(files)('%s', (file) => {
    const source = SOURCES[file] ?? ''
    expect(findViolations(source, file.endsWith('.css'))).toEqual([])
  })
})
