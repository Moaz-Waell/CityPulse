import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { CpBarChart, CpSkeleton } from '@/shared/design-system'
import type { Category, Crew, GroupBy, Window } from '../api/analyticsApi'
import { useResponseTimes } from '../api/queries'
import { GROUPS } from '../model/filters'
import { barRows } from '../model/mappers'
import { Panel, QueryBody } from './Panel'
import { Segmented } from './Segmented'

function Legend() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap items-center gap-4 text-caption text-text-muted" aria-hidden>
      <span className="inline-flex items-center gap-2">
        <span className="h-2 w-4 rounded-xs bg-primary" />
        {t('analytics.bars.p50')}
      </span>
      <span className="inline-flex items-center gap-2">
        <span className="h-3 w-0.5 rounded-xs bg-text-muted" />
        {t('analytics.bars.p90')}
      </span>
    </div>
  )
}

/** Response times (R4): p50 bars + p90 ticks by crew or category (`?group=`). */
export function ResponseTimesPanel({
  group,
  onGroupChange,
  window,
  crews,
  categories,
  className,
}: {
  group: GroupBy
  onGroupChange: (group: GroupBy) => void
  window: Window
  crews: readonly Crew[] | undefined
  categories: readonly Category[] | undefined
  className?: string
}) {
  const { t } = useTranslation()
  const query = useResponseTimes(group, window)
  const rows = useMemo(
    () => (query.data ? barRows(t, query.data, group, { crews, categories }) : []),
    [query.data, group, crews, categories, t],
  )
  return (
    <Panel
      title={t('analytics.bars.title')}
      testId="response-times"
      className={className}
      controls={
        <Segmented
          label={t('analytics.bars.groupLabel')}
          options={GROUPS.map((g) => ({ value: g, label: t(`analytics.bars.${g}`) }))}
          value={group}
          onChange={onGroupChange}
          testId="group-switch"
        />
      }
    >
      <QueryBody
        query={query}
        skeleton={
          <div className="flex flex-col gap-2" data-testid="panel-skeleton">
            <CpSkeleton className="h-6 w-full" />
            <CpSkeleton className="h-6 w-full" />
            <CpSkeleton className="h-6 w-full" />
          </div>
        }
      >
        {() => (
          <div className="flex flex-col gap-3">
            {rows.length > 0 ? <Legend /> : null}
            <CpBarChart
              rows={rows}
              label={t('analytics.bars.title')}
              emptyTitle={t('analytics.bars.empty')}
              emptyHelp={t('analytics.bars.emptyHelp')}
              showAll={(count) => t('analytics.bars.showAll', { count })}
              showFewer={t('analytics.bars.showFewer')}
            />
          </div>
        )}
      </QueryBody>
    </Panel>
  )
}
