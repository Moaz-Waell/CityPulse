import { Star } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type CpColumn, CpDataTable, CpEmptyState, CpSkeleton, type SortState } from '@/shared/design-system'
import type { Crew, Window } from '../api/analyticsApi'
import { useCrewRatings } from '../api/queries'
import { crewName, formatStars, type RatingSortKey, type RatingTableRow, sortRatings } from '../model/mappers'
import { Panel, QueryBody } from './Panel'

const DEFAULT_SORT: SortState = { key: 'quality', direction: 'desc' }

/** Crew ratings (R5): crew, speed ★, quality ★ (2 decimals), ratings count; every column sorts. */
export function CrewRatingsTable({ window, crews, className }: { window: Window; crews: readonly Crew[] | undefined; className?: string }) {
  const { t } = useTranslation()
  const query = useCrewRatings(window)
  const [sort, setSort] = useState<SortState>(DEFAULT_SORT)
  const rows = useMemo(
    () =>
      query.data
        ? sortRatings(query.data.rows, { key: sort.key as RatingSortKey, direction: sort.direction }, (id) => crewName(t, crews, id))
        : [],
    [query.data, sort, crews, t],
  )
  const columns: CpColumn<RatingTableRow>[] = [
    { key: 'crew', header: t('analytics.ratings.crew'), cell: (r) => r.name, sortable: true },
    { key: 'speed', header: t('analytics.ratings.speed'), cell: (r) => formatStars(r.avg_speed), sortable: true, numeric: true, align: 'end' },
    { key: 'quality', header: t('analytics.ratings.quality'), cell: (r) => formatStars(r.avg_quality), sortable: true, numeric: true, align: 'end' },
    { key: 'count', header: t('analytics.ratings.count'), cell: (r) => r.count, sortable: true, numeric: true, align: 'end' },
  ]
  return (
    <Panel title={t('analytics.ratings.title')} testId="crew-ratings" className={className}>
      <QueryBody
        query={query}
        skeleton={
          <div className="flex flex-col gap-2" data-testid="panel-skeleton">
            <CpSkeleton className="h-10 w-full" />
            <CpSkeleton className="h-10 w-full" />
          </div>
        }
      >
        {() => (
          <CpDataTable
            columns={columns}
            rows={rows}
            getRowId={(r) => String(r.crew_id)}
            sort={sort}
            onSortChange={setSort}
            caption={t('analytics.ratings.title')}
            empty={<CpEmptyState icon={Star} title={t('analytics.ratings.empty')} help={t('analytics.ratings.emptyHelp')} />}
          />
        )}
      </QueryBody>
    </Panel>
  )
}
