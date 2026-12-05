import { ListChecks } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpEmptyState } from '@/shared/design-system'
import { PageHeader } from './PageHeader'

/** Placeholder for the triage screen (manager surface, light by default). */
export function TriagePage() {
  const { t } = useTranslation()
  return (
    <>
      <PageHeader title={t('pages.triage.title')} />
      <div className="px-6">
        <CpEmptyState icon={ListChecks} title={t('pages.triage.emptyTitle')} help={t('pages.triage.emptyHelp')} />
      </div>
    </>
  )
}
