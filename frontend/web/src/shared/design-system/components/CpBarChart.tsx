import { ChartBar } from '@phosphor-icons/react'
import { useState } from 'react'
import { CpButton } from './CpButton'
import { CpEmptyState } from './CpEmptyState'
import { cn } from './cn'

/** Rows shown before "Show all" (DESIGN_SYSTEM §6). */
export const CP_BAR_CHART_MAX_ROWS = 20

export interface CpBarRow {
  id: string
  /** Start-aligned row label (crew or category name). */
  label: string
  /** Bar length (p50). */
  value: number
  /** Pre-formatted value + unit at the bar end, e.g. "42.5 min" (tabular numerals). */
  valueText: string
  /** Thin tick position (p90); omitted → no tick. */
  marker?: number
  /** Bar colour as a CSS colour (`var(--cp-cat-roads)`); default `primary`. */
  color?: string
  /** Full sentence for screen readers ("Crew A: median 42.5 minutes, …"). */
  srLabel: string
}

export interface CpBarChartProps {
  rows: readonly CpBarRow[]
  emptyTitle: string
  emptyHelp?: string
  showAll: (count: number) => string
  showFewer: string
  /** Accessible name of the list. */
  label?: string
  className?: string
}

function percent(value: number, max: number): string {
  if (max <= 0 || value <= 0) return '0%'
  return `${Number(Math.min(100, (value / max) * 100).toFixed(3))}%`
}

/**
 * Horizontal bars in plain HTML/CSS (no chart library, DESIGN_SYSTEM §6–7). Logical properties
 * only (`inline-size`, `inset-inline-start`), so the bars grow from the start edge in RTL as well.
 */
export function CpBarChart({ rows, emptyTitle, emptyHelp, showAll, showFewer, label, className }: CpBarChartProps) {
  const [expanded, setExpanded] = useState(false)
  if (rows.length === 0) return <CpEmptyState icon={ChartBar} title={emptyTitle} help={emptyHelp} className={className} />

  const max = Math.max(...rows.map((r) => Math.max(r.value, r.marker ?? 0)))
  const visible = expanded ? rows : rows.slice(0, CP_BAR_CHART_MAX_ROWS)
  const overflow = rows.length > CP_BAR_CHART_MAX_ROWS

  return (
    <div className={cn('flex flex-col gap-2', className)}>
      <ul aria-label={label} className="flex flex-col gap-1">
        {visible.map((row) => (
          <li
            key={row.id}
            aria-label={row.srLabel}
            data-testid="cp-bar-row"
            className="flex h-8 items-center gap-3 text-body text-text"
          >
            <span aria-hidden className="w-2/5 shrink-0 truncate text-start" title={row.label}>
              {row.label}
            </span>
            <span aria-hidden className="relative h-4 min-w-0 flex-1 rounded-xs bg-surface-sunken">
              <span
                data-testid="cp-bar"
                className={cn('absolute inset-y-0 start-0 rounded-xs', row.color ? undefined : 'bg-primary')}
                style={{ inlineSize: percent(row.value, max), ...(row.color ? { backgroundColor: row.color } : {}) }}
              />
              {row.marker !== undefined ? (
                <span
                  data-testid="cp-bar-marker"
                  className="absolute -inset-y-1 w-0.5 -translate-x-1/2 rounded-xs bg-text-muted rtl:translate-x-1/2"
                  style={{ insetInlineStart: percent(row.marker, max) }}
                />
              ) : null}
            </span>
            <span aria-hidden className="w-20 shrink-0 text-end text-label text-text tnum">
              {row.valueText}
            </span>
          </li>
        ))}
      </ul>
      {overflow ? (
        <div>
          <CpButton variant="ghost" size="dense" onClick={() => setExpanded((e) => !e)}>
            {expanded ? showFewer : showAll(rows.length)}
          </CpButton>
        </div>
      ) : null}
    </div>
  )
}
