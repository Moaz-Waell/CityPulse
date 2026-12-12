import { useTranslation } from 'react-i18next'
import { type Period, PERIODS } from '../model/filters'
import { Segmented } from './Segmented'

/** 7 / 30 / 90 days (R1). */
export function PeriodChips({ value, onChange }: { value: Period; onChange: (period: Period) => void }) {
  const { t } = useTranslation()
  return (
    <Segmented
      label={t('analytics.period.label')}
      options={PERIODS.map((p) => ({ value: p, label: t('analytics.period.days', { count: p }) }))}
      value={value}
      onChange={onChange}
      testId="period-chips"
    />
  )
}
