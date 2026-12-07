import { ArrowClockwise, WarningCircle } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpButton } from './CpButton'
import { cn } from './cn'

export interface CpErrorStateProps {
  /** The problem+json `title`, in plain language. */
  title: string
  /** The problem+json `detail`, if any. */
  description?: string
  /** Pass only when the problem is `retryable: true`; no button otherwise (DESIGN_SYSTEM §6). */
  onRetry?: () => void
  className?: string
}

/** Icon (48), one-line title, one-line help, at most one "Try again" action. */
export function CpErrorState({ title, description, onRetry, className }: CpErrorStateProps) {
  const { t } = useTranslation()
  return (
    <div role="alert" className={cn('flex flex-col items-center gap-2 px-6 py-10 text-center', className)}>
      <WarningCircle size={48} className="text-warning" aria-hidden />
      <p className="text-h3 text-text">{title}</p>
      {description ? <p className="text-body text-text-muted">{description}</p> : null}
      {onRetry ? (
        <div className="mt-2">
          <CpButton variant="secondary" size="dense" icon={ArrowClockwise} onClick={onRetry}>
            {t('common.tryAgain')}
          </CpButton>
        </div>
      ) : null}
    </div>
  )
}
