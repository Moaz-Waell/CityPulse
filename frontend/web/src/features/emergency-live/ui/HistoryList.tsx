import { ClockCounterClockwise } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { EMERGENCY_BRANCHES, EMERGENCY_STATES } from '@/entities/emergency'
import { isProblemError } from '@/shared/api/problem'
import {
  type BranchKey,
  CpBranchTag,
  CpButton,
  CpEmptyState,
  CpErrorState,
  CpPriorityChip,
  CpSkeleton,
  CpStatusBadge,
  type EmergencyStatusKey,
  type PriorityKey,
} from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import type { AlertStatus, Branch } from '../api/emergencyApi'
import { useHistory } from '../api/queries'
import { subTypeKey } from '../model/labels'

const RANGES = { '24h': 24 * 3600 * 1000, '7d': 7 * 24 * 3600 * 1000 } as const
type Range = keyof typeof RANGES

const selectClass = 'h-8 rounded-sm border border-border-strong bg-surface px-2 text-label text-text focus-visible:focus-ring'

/** R8: `GET /history` (last 24 h / 7 days, branch, status) with cursor "Load more". Row → detail. */
export function HistoryList({ onOpen }: { onOpen: (id: string) => void }) {
  const { t } = useTranslation()
  const [range, setRange] = useState<{ key: Range; from: string }>(() => ({
    key: '7d',
    from: new Date(Date.now() - RANGES['7d']).toISOString(),
  }))
  const [branch, setBranch] = useState<Branch | ''>('')
  const [status, setStatus] = useState<AlertStatus | ''>('')
  const filters = useMemo(
    () => ({ from: range.from, branch: branch || undefined, status: status || undefined }),
    [range.from, branch, status],
  )
  const query = useHistory(filters)
  const items = query.data?.pages.flatMap((p) => p.items) ?? []
  const retryable = isProblemError(query.error) && query.error.retryable

  return (
    <div className="flex flex-col gap-3" data-testid="history-list">
      <div className="flex flex-wrap items-center gap-2">
        <label className="sr-only" htmlFor="history-range">
          {t('dispatcher.history.range')}
        </label>
        <select
          id="history-range"
          className={selectClass}
          value={range.key}
          onChange={(e) => {
            const key = e.target.value as Range
            setRange({ key, from: new Date(Date.now() - RANGES[key]).toISOString() })
          }}
        >
          <option value="24h">{t('dispatcher.history.range24h')}</option>
          <option value="7d">{t('dispatcher.history.range7d')}</option>
        </select>
        <label className="sr-only" htmlFor="history-branch">
          {t('dispatcher.classify.branch')}
        </label>
        <select id="history-branch" className={selectClass} value={branch} onChange={(e) => setBranch(e.target.value as Branch | '')}>
          <option value="">{t('dispatcher.history.branchAll')}</option>
          {EMERGENCY_BRANCHES.map((b) => (
            <option key={b} value={b}>
              {t(`branch.${b}`)}
            </option>
          ))}
        </select>
        <label className="sr-only" htmlFor="history-status">
          {t('dispatcher.history.statusAll')}
        </label>
        <select id="history-status" className={selectClass} value={status} onChange={(e) => setStatus(e.target.value as AlertStatus | '')}>
          <option value="">{t('dispatcher.history.statusAll')}</option>
          {EMERGENCY_STATES.map((s) => (
            <option key={s} value={s}>
              {t(`status.emergency.${s}`)}
            </option>
          ))}
        </select>
      </div>
      {query.isPending ? (
        <CpSkeleton className="h-20 w-full" />
      ) : query.isError ? (
        <CpErrorState title={t('dispatcher.history.error')} onRetry={retryable ? () => void query.refetch() : undefined} />
      ) : items.length === 0 ? (
        <CpEmptyState icon={ClockCounterClockwise} title={t('dispatcher.history.empty')} />
      ) : (
        <ul className="flex flex-col" data-testid="history-rows">
          {items.map((a) => (
            <li key={a.id}>
              <button
                type="button"
                onClick={() => onOpen(a.id)}
                data-testid="history-row"
                data-alert-id={a.id}
                className="flex w-full flex-wrap items-center gap-2 border-b border-border px-2 py-2 text-start text-label hover:bg-surface"
              >
                <CpPriorityChip priority={a.priority as PriorityKey} />
                <CpBranchTag branch={a.branch as BranchKey} />
                <span className="min-w-0 flex-1 truncate">{t(subTypeKey(a.sub_type))}</span>
                <CpStatusBadge kind="emergency" status={a.status as EmergencyStatusKey} />
                <span className="tnum w-full text-caption text-text-muted">{formatDateTime(a.created_at)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {query.hasNextPage ? (
        <CpButton
          variant="secondary"
          size="dense"
          loading={query.isFetchingNextPage}
          onClick={() => void query.fetchNextPage()}
          data-testid="history-more"
        >
          {t('dispatcher.history.loadMore')}
        </CpButton>
      ) : null}
    </div>
  )
}
