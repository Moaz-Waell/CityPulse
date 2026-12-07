import { Funnel, X } from '@phosphor-icons/react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { TICKET_STATUS_GROUP_KEYS, type TicketStatusGroup } from '@/entities/ticket'
import { CpButton, cn, cssVar } from '@/shared/design-system'
import { CIVIC_PIN_TOKENS } from '@/shared/map/layers'
import type { Category, Zone } from '../api/civicApi'
import type { CivicFilters } from '../model/filters'

export interface FilterBarProps {
  filters: CivicFilters
  categories: readonly Category[]
  /** Null for a DISPATCHER: the zone filter is not rendered at all (R3). */
  zones: readonly Zone[] | null
  onChange: (next: Partial<CivicFilters>) => void
  onClear: () => void
}

const SELECT =
  'h-8 rounded-sm border border-border-strong bg-surface px-2 text-body text-text focus-visible:focus-ring'

/** Status groups (multi-select chips), category, zone (MANAGER), "only in view", clear all. */
export function FilterBar({ filters, categories, zones, onChange, onClear }: FilterBarProps) {
  const { t } = useTranslation()
  const id = useId()

  const toggleGroup = (group: TicketStatusGroup) => {
    const has = filters.groups.includes(group)
    onChange({ groups: has ? filters.groups.filter((g) => g !== group) : [...filters.groups, group] })
  }

  return (
    <div
      role="group"
      aria-label={t('civic.filters.label')}
      className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-border bg-surface px-4 py-2"
    >
      <Funnel size={16} className="text-text-muted" aria-hidden />
      <fieldset className="flex flex-wrap items-center gap-1">
        <legend className="sr-only">{t('civic.filters.status')}</legend>
        {TICKET_STATUS_GROUP_KEYS.map((group) => {
          const on = filters.groups.includes(group)
          return (
            <button
              key={group}
              type="button"
              aria-pressed={on}
              onClick={() => toggleGroup(group)}
              className={cn(
                'inline-flex h-8 items-center gap-2 rounded-sm border px-3 text-label transition-colors duration-fast',
                on
                  ? 'border-primary bg-primary-subtle text-text'
                  : 'border-border bg-surface text-text-muted hover:bg-surface-sunken',
              )}
            >
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: cssVar(CIVIC_PIN_TOKENS[group]) }}
                aria-hidden
              />
              {t(`civic.groups.${group}`)}
            </button>
          )
        })}
      </fieldset>

      <div className="flex items-center gap-2">
        <label htmlFor={`${id}-category`} className="text-label text-text-muted">
          {t('civic.filters.category')}
        </label>
        <select
          id={`${id}-category`}
          className={SELECT}
          value={filters.categoryId ?? ''}
          onChange={(e) => onChange({ categoryId: e.target.value ? Number(e.target.value) : null })}
        >
          <option value="">{t('civic.filters.allCategories')}</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </div>

      {zones ? (
        <div className="flex items-center gap-2">
          <label htmlFor={`${id}-zone`} className="text-label text-text-muted">
            {t('civic.filters.zone')}
          </label>
          <select
            id={`${id}-zone`}
            className={SELECT}
            value={filters.zoneId ?? ''}
            onChange={(e) => onChange({ zoneId: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">{t('civic.filters.allZones')}</option>
            {zones.map((z) => (
              <option key={z.id} value={z.id}>
                {z.name}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      <label className="inline-flex items-center gap-2 text-body text-text">
        <input
          type="checkbox"
          className="h-4 w-4 accent-primary"
          checked={filters.inView}
          onChange={(e) => onChange({ inView: e.target.checked })}
        />
        {t('civic.filters.inView')}
      </label>

      <CpButton variant="ghost" size="dense" icon={X} onClick={onClear} className="ms-auto">
        {t('civic.filters.clear')}
      </CpButton>
    </div>
  )
}
