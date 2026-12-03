import { cn } from './cn'

export interface CpKpiDelta {
  /** Pre-formatted, e.g. "−12%" or "+3 min". */
  text: string
  /** true → success colour, false → warning colour. Never red (DESIGN_SYSTEM §6). */
  favourable: boolean
}

export interface CpKpiTileProps {
  label: string
  /** Pre-formatted value; rendered with tabular numerals. */
  value: string
  unit?: string
  delta?: CpKpiDelta
  className?: string
}

export function CpKpiTile({ label, value, unit, delta, className }: CpKpiTileProps) {
  return (
    <div className={cn('flex flex-col gap-1 rounded-md border border-border bg-surface p-4', className)}>
      <span className="text-caption text-text-muted">{label}</span>
      <span className="text-display text-text tnum" data-testid="kpi-value">
        {value}
        {unit ? <span className="ms-1 text-label text-text-muted">{unit}</span> : null}
      </span>
      {delta ? (
        <span className={cn('text-caption tnum', delta.favourable ? 'text-success' : 'text-warning')}>{delta.text}</span>
      ) : null}
    </div>
  )
}
