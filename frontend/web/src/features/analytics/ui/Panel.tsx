import { ArrowClockwise } from '@phosphor-icons/react'
import type { UseQueryResult } from '@tanstack/react-query'
import { type ReactNode, useEffect, useId } from 'react'
import { useTranslation } from 'react-i18next'
import { isProblemError } from '@/shared/api/problem'
import { useRetryCountdown } from '@/shared/api/retryWait'
import { cn, CpButton, CpErrorState } from '@/shared/design-system'

/** One analytics panel: title row with its own controls, then the body. */
export function Panel({
  title,
  controls,
  children,
  className,
  testId,
}: {
  title: string
  controls?: ReactNode
  children: ReactNode
  className?: string
  testId?: string
}) {
  const id = useId()
  return (
    <section
      aria-labelledby={id}
      data-testid={testId}
      className={cn('flex min-w-0 flex-col gap-3 rounded-md border border-border bg-surface p-4', className)}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={id} className="text-h3 text-text">
          {title}
        </h2>
        {controls ? <div className="flex flex-wrap items-center gap-2">{controls}</div> : null}
      </div>
      {children}
    </section>
  )
}

/**
 * Loading → skeleton; error → `CpErrorState` (R6): "Try again" only for a retryable problem, and
 * after a `503` it stays disabled while "Wait N s" counts down (§18, `retryWait.ts`). Each panel
 * loads independently. The countdown lives here (mounted for the whole panel life) so the
 * back-off grows across consecutive 503s and resets after a success.
 */
export function QueryBody<T>({
  query,
  skeleton,
  children,
}: {
  query: UseQueryResult<T>
  skeleton: ReactNode
  children: (data: T) => ReactNode
}) {
  const { t } = useTranslation()
  const countdown = useRetryCountdown()
  const { error, errorUpdatedAt, dataUpdatedAt } = query
  const { start, reset } = countdown

  useEffect(() => {
    if (errorUpdatedAt && isProblemError(error) && error.status === 503) start(error)
  }, [errorUpdatedAt]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (dataUpdatedAt) reset()
  }, [dataUpdatedAt, reset])

  if (query.data !== undefined) return <>{children(query.data)}</>
  if (query.isError && !query.isFetching) {
    const problem = isProblemError(error) ? error : null
    const title =
      problem === null ? t('analytics.errors.generic') : problem.status === 0 ? t('analytics.errors.network') : problem.title
    const retryable = problem?.retryable === true
    const waiting = countdown.seconds > 0
    return (
      <div className="flex flex-col items-center">
        <CpErrorState
          title={title}
          description={problem && problem.status !== 0 ? problem.detail : undefined}
          onRetry={retryable && !waiting ? () => void query.refetch() : undefined}
        />
        {retryable && waiting ? (
          <div className="flex flex-col items-center gap-2 pb-6" data-testid="retry-wait">
            <p className="text-caption text-text-muted tnum" role="status">
              {t('analytics.errors.wait', { seconds: countdown.seconds })}
            </p>
            <CpButton variant="secondary" size="dense" icon={ArrowClockwise} disabled>
              {t('common.tryAgain')}
            </CpButton>
          </div>
        ) : null}
      </div>
    )
  }
  return <>{skeleton}</>
}
