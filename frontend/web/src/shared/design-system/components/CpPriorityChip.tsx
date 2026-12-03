import { useTranslation } from 'react-i18next'
import { cssVar, PRIORITY_STYLES, type PriorityKey } from '../statusVocabulary'
import { cn } from './cn'

/** P1 white on red · P2 amber · P3 neutral (DESIGN_SYSTEM §3.2). */
export function CpPriorityChip({ priority, className }: { priority: PriorityKey; className?: string }) {
  const { t } = useTranslation()
  const style = PRIORITY_STYLES[priority]
  return (
    <span
      data-priority={priority}
      className={cn('inline-flex items-center rounded-xs px-2 py-0.5 text-label tnum', className)}
      style={{ color: cssVar(style.fg), backgroundColor: cssVar(style.bg) }}
    >
      {t(style.labelKey)}
    </span>
  )
}
