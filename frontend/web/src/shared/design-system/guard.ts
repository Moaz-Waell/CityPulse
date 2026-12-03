/**
 * Design-token guard (task P0-04 R3, DESIGN_SYSTEM §9 "no hex literals outside tokens.css").
 * Pure functions so the rules are unit-tested; guard.test.ts runs them over src/.
 *
 * Fails on:
 *  - raw hex colours anywhere in a .ts/.tsx/.css file (tokens.css is the only exception);
 *  - Tailwind arbitrary VALUES in class strings: `w-[320px]`, `text-[#…]`, `p-[13px]`,
 *    `bg-[var(--x)]`, `w-(--x)`, arbitrary properties `[mask-type:luminance]`.
 * Allows Tailwind arbitrary VARIANTS (Radix styling needs them): `data-[state=open]:…`,
 * `aria-[…]:…`, `group-data-[…]:…`, `peer-data-[…]:…`, `supports-[…]:…`, `[&>svg]:…`.
 */
export const RAW_HEX = /#[0-9a-fA-F]{3,8}\b/g

/** Splits a class token on top-level `:` (outside brackets/parens) → [...variants, utility]. */
export function splitVariants(token: string): string[] {
  const parts: string[] = []
  let depth = 0
  let current = ''
  for (const ch of token) {
    if (ch === '[' || ch === '(') depth++
    else if (ch === ']' || ch === ')') depth = Math.max(0, depth - 1)
    if (ch === ':' && depth === 0) {
      parts.push(current)
      current = ''
    } else {
      current += ch
    }
  }
  parts.push(current)
  return parts
}

const ARBITRARY_VALUE = /-\[|-\(/
const ARBITRARY_PROPERTY = /^!?\[[a-z-]+:.+\]$/

/** True when the class token uses an arbitrary value or property (variants are ignored). */
export function isArbitraryValueClass(token: string): boolean {
  const utility = splitVariants(token).at(-1) ?? ''
  return ARBITRARY_VALUE.test(utility) || ARBITRARY_PROPERTY.test(utility)
}

const STRING_LITERAL = /(['"`])((?:\\.|(?!\1)[^\\])*)\1/g

export interface GuardViolation {
  line: number
  kind: 'raw-hex' | 'arbitrary-value'
  text: string
}

function lineOf(source: string, index: number): number {
  return source.slice(0, index).split('\n').length
}

/** Blanks block comments and whole-line `//` comments (keeps line numbers). */
export function stripComments(source: string): string {
  return source
    .replace(/\/\*[\s\S]*?\*\//g, (c) => c.replace(/[^\n]/g, ' '))
    .replace(/^\s*\/\/.*$/gm, (c) => ' '.repeat(c.length))
}

/** Scans one source file. `isCss` limits the scan to raw hex. */
export function findViolations(source: string, isCss = false): GuardViolation[] {
  const out: GuardViolation[] = []
  for (const m of source.matchAll(RAW_HEX)) {
    out.push({ line: lineOf(source, m.index), kind: 'raw-hex', text: m[0] })
  }
  if (isCss) return out
  for (const m of stripComments(source).matchAll(STRING_LITERAL)) {
    const body = m[2] ?? ''
    for (const token of body.split(/\s+/)) {
      if (token && isArbitraryValueClass(token)) {
        out.push({ line: lineOf(source, m.index), kind: 'arbitrary-value', text: token })
      }
    }
  }
  return out
}
