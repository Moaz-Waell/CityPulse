/**
 * Arabic-Indic (U+0660–0669) and Persian (U+06F0–06F9) digits → ASCII; everything else is kept.
 * The server accepts ASCII digits only, so phone and code inputs convert before validating and
 * sending (CLAUDE.md §7.2, architecture §21.6 #1).
 */
export function toAsciiDigits(s: string): string {
  return s.replace(/[٠-٩۰-۹]/g, (d) => {
    const code = d.charCodeAt(0)
    return String(code - (code >= 0x06f0 ? 0x06f0 : 0x0660))
  })
}
