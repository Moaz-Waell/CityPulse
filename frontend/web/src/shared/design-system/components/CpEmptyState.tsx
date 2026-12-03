import { type Icon, Tray } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { cn } from './cn'

export interface CpEmptyStateProps {
  title: string
  help?: string
  icon?: Icon
  /** One action at most (DESIGN_SYSTEM §6). */
  action?: ReactNode
  className?: string
}

export function CpEmptyState({ title, help, icon: IconCmp = Tray, action, className }: CpEmptyStateProps) {
  return (
    <div className={cn('flex flex-col items-center gap-2 px-6 py-10 text-center', className)}>
      <IconCmp size={48} className="text-text-muted" aria-hidden />
      <p className="text-h3 text-text">{title}</p>
      {help ? <p className="text-body text-text-muted">{help}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  )
}
