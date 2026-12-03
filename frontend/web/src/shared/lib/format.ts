/** Display formatting helpers. Times from the API are UTC ISO 8601 with `Z` (CLAUDE.md §5). */

const pad = (n: number) => String(n).padStart(2, '0')

/** Elapsed time as m:ss or h:mm:ss (used by live alert timers; render with `tnum`). */
export function formatElapsed(fromIso: string, now: Date = new Date()): string {
  const total = Math.max(0, Math.floor((now.getTime() - Date.parse(fromIso)) / 1000))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}

export function formatDateTime(iso: string, locale = 'en-GB', timeZone = 'Africa/Cairo'): string {
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone,
  }).format(new Date(iso))
}

export function formatNumber(value: number, locale = 'en', maximumFractionDigits = 1): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits }).format(value)
}

export function formatDistance(meters: number, locale = 'en'): string {
  return meters < 1000 ? `${formatNumber(meters, locale, 0)} m` : `${formatNumber(meters / 1000, locale)} km`
}

/** Short id for tables (full UUID stays in the tooltip / detail). */
export function shortId(id: string): string {
  return id.slice(0, 8)
}
