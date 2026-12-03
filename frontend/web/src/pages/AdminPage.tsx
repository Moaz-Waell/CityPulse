import { Gear } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpEmptyState } from '@/shared/design-system'
import { PageHeader } from './PageHeader'

/** Placeholder for the admin screen (manager surface, light by default). */
export function AdminPage() {
  const { t } = useTranslation()
  return (
    <>
      <PageHeader title={t('pages.admin.title')} />
      <div className="px-6">
        <CpEmptyState icon={Gear} title={t('pages.admin.emptyTitle')} help={t('pages.admin.emptyHelp')} />
      </div>
    </>
  )
}
