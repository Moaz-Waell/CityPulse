import { CircleNotch, type Icon } from '@phosphor-icons/react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { cn } from './cn'

export type CpButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'emergency'
export type CpButtonSize = 'default' | 'dense'

export interface CpButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: CpButtonVariant
  /** default = 40 px, dense = 32 px (console). */
  size?: CpButtonSize
  icon?: Icon
  /** Spinner replaces the icon; the label stays so the width never changes. */
  loading?: boolean
  /** `danger` is an outline; filled only inside a confirm dialog (DESIGN_SYSTEM §6). */
  filled?: boolean
  children: ReactNode
}

const VARIANT: Record<CpButtonVariant, string> = {
  primary: 'bg-primary text-on-primary hover:bg-primary-hover border border-transparent',
  secondary: 'bg-surface text-text border border-border-strong hover:bg-surface-sunken',
  ghost: 'bg-transparent text-text border border-transparent hover:bg-surface-sunken',
  danger: 'bg-transparent text-danger border border-danger hover:bg-emergency-subtle',
  emergency: 'bg-emergency text-on-emergency border border-transparent hover:bg-emergency-hover',
}

const DANGER_FILLED = 'bg-emergency text-on-emergency border border-transparent hover:bg-emergency-hover'

export function CpButton({
  variant = 'primary',
  size = 'default',
  icon: IconCmp,
  loading = false,
  filled = false,
  disabled,
  className,
  children,
  type = 'button',
  ...rest
}: CpButtonProps) {
  const iconSize = size === 'dense' ? 14 : 16
  return (
    <button
      type={type}
      data-variant={variant}
      aria-busy={loading || undefined}
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-md px-4 text-label font-sans whitespace-nowrap',
        'transition-colors duration-fast ease-standard focus-visible:focus-ring',
        'disabled:cursor-not-allowed disabled:opacity-60',
        size === 'dense' ? 'h-8 px-3' : 'h-10',
        variant === 'danger' && filled ? DANGER_FILLED : VARIANT[variant],
        className,
      )}
      {...rest}
    >
      {loading ? (
        <CircleNotch size={iconSize} className="animate-cp-spin" aria-hidden data-testid="cp-button-spinner" />
      ) : IconCmp ? (
        <IconCmp size={iconSize} aria-hidden />
      ) : null}
      <span>{children}</span>
    </button>
  )
}
