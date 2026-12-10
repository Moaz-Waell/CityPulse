import { Scales } from '@phosphor-icons/react'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { isProblemError } from '@/shared/api/problem'
import { cn, CpButton, CpEmptyState, CpErrorState, CpSkeleton } from '@/shared/design-system'
import type { DisputeStatus } from '../api/disputesApi'
import { useCategories, useCrews, useDisputes } from '../api/queries'
import { DisputeCard } from './DisputeCard'

const STATUSES: readonly DisputeStatus[] = ['OPEN', 'ACCEPTED', 'REJECTED']

const parseStatus = (raw: string | null): DisputeStatus =>
  (STATUSES as readonly string[]).includes(raw ?? '') ? (raw as DisputeStatus) : 'OPEN'

/**
 * Disputes review (R5): filter chips OPEN / ACCEPTED / REJECTED (URL `?status=`), 20 per page with
 * "Load more". Expired photo URLs: the first image error refetches the list once; later errors
 * show "Photo not available".
 */
export function DisputesList() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const status = parseStatus(params.get('status'))
  const list = useDisputes(status)
  const crews = useCrews()
  const categories = useCategories()
  const items = list.data?.pages.flatMap((p) => p.items) ?? []
  const refetched = useRef(false)

  const onImageError = () => {
    if (refetched.current) return false
    refetched.current = true
    void list.refetch()
    return true
  }

  const setStatus = (next: DisputeStatus) =>
    setParams(
      (p) => {
        const out = new URLSearchParams(p)
        if (next === 'OPEN') out.delete('status')
        else out.set('status', next)
        return out
      },
      { replace: true },
    )

  return (
    <div className="flex flex-col gap-4 px-6 pb-6">
      <div role="group" aria-label={t('disputes.filters.label')} className="flex gap-2">
        {STATUSES.map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={status === s}
            data-testid={`disputes-filter-${s}`}
            onClick={() => setStatus(s)}
            className={cn(
              'h-8 rounded-xs border px-3 text-label focus-visible:focus-ring',
              status === s
                ? 'border-primary bg-primary-subtle text-primary'
                : 'border-border-strong text-text-muted hover:bg-surface-sunken',
            )}
          >
            {t(`disputes.filters.${s}`)}
          </button>
        ))}
      </div>

      <section aria-label={t('disputes.list.label')} aria-busy={list.isPending} className="flex flex-col gap-4">
        {list.isPending ? (
          <>
            <span className="sr-only">{t('disputes.list.loading')}</span>
            <CpSkeleton className="aspect-video w-full" />
          </>
        ) : list.isError && items.length === 0 ? (
          <CpErrorState
            title={isProblemError(list.error) ? list.error.title : t('disputes.problems.generic')}
            description={isProblemError(list.error) ? list.error.detail : undefined}
            onRetry={isProblemError(list.error) && list.error.retryable ? () => void list.refetch() : undefined}
          />
        ) : items.length === 0 ? (
          <CpEmptyState icon={Scales} title={t('disputes.list.empty')} help={t('disputes.list.emptyHelp')} />
        ) : (
          items.map((d) => (
            <DisputeCard key={d.id} dispute={d} categories={categories.data} crews={crews.data} onImageError={onImageError} />
          ))
        )}
      </section>

      {list.hasNextPage ? (
        <div className="flex justify-center">
          <CpButton
            variant="secondary"
            size="dense"
            data-testid="disputes-load-more"
            loading={list.isFetchingNextPage}
            onClick={() => void list.fetchNextPage()}
          >
            {t('disputes.list.loadMore')}
          </CpButton>
        </div>
      ) : null}
    </div>
  )
}
