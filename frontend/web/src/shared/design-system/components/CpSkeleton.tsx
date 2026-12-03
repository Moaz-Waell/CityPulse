import { cn } from './cn'

/** Loading placeholder. Size it with token utilities (e.g. `h-4 w-full`). Shimmer stops under reduced motion. */
export function CpSkeleton({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      data-testid="cp-skeleton"
      className={cn('block rounded-sm bg-surface-sunken animate-cp-shimmer', className ?? 'h-4 w-full')}
    />
  )
}
