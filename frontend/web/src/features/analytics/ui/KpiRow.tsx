import { useTranslation } from 'react-i18next'
import { CpKpiTile } from '@/shared/design-system'
import { type KpiValues, NO_VALUE } from '../model/mappers'

function Tile({ label, value, unit, sr, secondary }: { label: string; value: string; unit?: string; sr: string; secondary?: string | null }) {
  return (
    <div className="relative" data-testid="kpi">
      <p className="sr-only">{sr}</p>
      <div aria-hidden>
        <CpKpiTile label={label} value={value} unit={value === NO_VALUE ? undefined : unit} className="h-full pb-10" />
        {secondary ? (
          <span className="absolute bottom-4 start-4 text-caption text-text-muted tnum" data-testid="kpi-secondary">
            {secondary}
          </span>
        ) : null}
      </div>
    </div>
  )
}

/**
 * Four `CpKpiTile`s (R2): open defects, median response time, average rating (speed below),
 * open disputes. No delta in M3 (the API has no previous period). Each value has a full
 * screen-reader sentence (R8); "—" while loading or when `overall` is null.
 */
export function KpiRow({ values }: { values: KpiValues }) {
  const { t } = useTranslation()
  const sr = (label: string, value: string, key: string, options: Record<string, unknown> = {}) =>
    value === NO_VALUE ? t('analytics.kpi.srNoData', { label }) : t(key, { value, ...options })
  const openDefects = t('analytics.kpi.openDefects')
  const median = t('analytics.kpi.medianResponse')
  const rating = t('analytics.kpi.avgRating')
  const disputes = t('analytics.kpi.openDisputes')
  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-4" data-testid="kpi-row">
      <Tile label={openDefects} value={values.openDefects} sr={sr(openDefects, values.openDefects, 'analytics.kpi.srOpenDefects')} />
      <Tile
        label={median}
        value={values.median}
        unit={t('analytics.kpi.unitMin')}
        sr={sr(median, values.median, 'analytics.kpi.srMedian')}
      />
      <Tile
        label={rating}
        value={values.rating}
        unit={t('analytics.kpi.unitStars')}
        sr={sr(rating, values.rating, 'analytics.kpi.srRating', { quality: values.rating, speed: values.speed })}
        secondary={values.speed ? t('analytics.kpi.speed', { value: values.speed }) : null}
      />
      <Tile label={disputes} value={values.disputes} sr={sr(disputes, values.disputes, 'analytics.kpi.srOpenDisputes')} />
    </div>
  )
}
