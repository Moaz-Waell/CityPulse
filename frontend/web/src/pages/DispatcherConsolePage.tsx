import { Siren } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpEmptyState, CpMapContainer } from '@/shared/design-system'

/** Dispatcher live console (dark by default): 320 px alert rail + live map. Filled by P3-04. */
export function DispatcherConsolePage() {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-0 min-w-console flex-1">
      <aside
        aria-label={t('pages.dispatcher.queueTitle')}
        className="flex w-rail shrink-0 flex-col border-e border-border bg-surface-sunken"
        data-testid="dispatcher-rail"
      >
        <h1 className="flex h-12 items-center px-4 text-h3 text-text">{t('pages.dispatcher.queueTitle')}</h1>
        <CpEmptyState icon={Siren} title={t('pages.dispatcher.emptyTitle')} help={t('pages.dispatcher.emptyHelp')} />
      </aside>
      <section className="min-h-0 flex-1" aria-label={t('pages.dispatcher.title')}>
        <CpMapContainer />
      </section>
    </div>
  )
}
