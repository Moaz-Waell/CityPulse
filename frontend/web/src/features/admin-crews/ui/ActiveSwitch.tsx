import { cn } from '@/shared/design-system'

/**
 * On/off switch (`role="switch"`; Radix Switch is not a dependency). The thumb moves with
 * logical `start`/`end`, so it mirrors in RTL.
 */
export function ActiveSwitch({
  checked,
  label,
  disabled,
  onToggle,
}: {
  checked: boolean
  /** Accessible name, e.g. "Active: Roads". */
  label: string
  disabled?: boolean
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={(e) => {
        e.stopPropagation()
        onToggle()
      }}
      className={cn(
        'relative inline-flex h-5 w-10 shrink-0 items-center rounded-full border border-transparent transition-colors duration-fast',
        'disabled:cursor-not-allowed disabled:opacity-60',
        checked ? 'bg-primary' : 'bg-border-strong',
      )}
    >
      <span
        aria-hidden
        className={cn(
          'absolute top-0.5 h-4 w-4 rounded-full bg-surface shadow-e1 transition-all duration-fast',
          checked ? 'end-0.5' : 'start-0.5',
        )}
      />
    </button>
  )
}
