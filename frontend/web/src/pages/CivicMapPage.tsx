import { MapTrifold } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpEmptyState, CpMapContainer } from '@/shared/design-system'

/** Civic ticket map (manager surface, light by default). Pins + table come with the civic-map feature. */
export function CivicMapPage() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-0 flex-1">
      <aside className="flex w-rail shrink-0 flex-col border-e border-border bg-surface-sunken">
        <h1 className="flex h-12 items-center px-4 text-h3 text-text">{t('pages.civic.title')}</h1>
        <CpEmptyState icon={MapTrifold} title={t('pages.civic.emptyTitle')} help={t('pages.civic.emptyHelp')} />
      </aside>
      <section className="min-h-0 flex-1" aria-label={t('pages.civic.title')}>
        <CpMapContainer />
      </section>
    </div>
  )
}
