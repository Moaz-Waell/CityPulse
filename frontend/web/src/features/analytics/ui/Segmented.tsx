import { cn } from '@/shared/design-system'

export interface SegmentOption<V extends string | number> {
  value: V
  label: string
}

/** A small group of toggle buttons (`aria-pressed`), keyboard reachable with Tab (R8). */
export function Segmented<V extends string | number>({
  label,
  options,
  value,
  onChange,
  testId,
}: {
  label: string
  options: readonly SegmentOption<V>[]
  value: V
  onChange: (value: V) => void
  testId?: string
}) {
  return (
    <div role="group" aria-label={label} data-testid={testId} className="inline-flex h-8 items-center gap-1">
      {options.map((o) => {
        const active = o.value === value
        return (
          <button
            key={String(o.value)}
            type="button"
            aria-pressed={active}
            onClick={() => {
              if (!active) onChange(o.value)
            }}
            className={cn(
              'inline-flex h-8 items-center rounded-xs border px-3 text-label transition-colors duration-fast tnum',
              active
                ? 'border-primary bg-primary-subtle text-primary'
                : 'border-border-strong bg-surface text-text-muted hover:bg-surface-sunken hover:text-text',
            )}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
