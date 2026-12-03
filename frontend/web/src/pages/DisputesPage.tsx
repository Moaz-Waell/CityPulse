import { Scales } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpEmptyState } from '@/shared/design-system'
import { PageHeader } from './PageHeader'

/** Placeholder for the disputes screen (manager surface, light by default). */
export function DisputesPage() {
  const { t } = useTranslation()
  return (
    <>
      <PageHeader title={t('pages.disputes.title')} />
      <div className="px-6">
        <CpEmptyState icon={Scales} title={t('pages.disputes.emptyTitle')} help={t('pages.disputes.emptyHelp')} />
      </div>
    </>
  )
}
