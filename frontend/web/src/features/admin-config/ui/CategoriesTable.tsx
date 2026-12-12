import { PencilSimple, Plus, Tag } from '@phosphor-icons/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { categoryLabel } from '@/entities/ticket'
import { isProblemError } from '@/shared/api/problem'
import { type CpColumn, CpButton, CpDataTable, CpEmptyState, CpErrorState, CpSkeleton } from '@/shared/design-system'
import { type Category, updateCategory } from '../api/adminConfigApi'
import { useAllCategories, useConfigInvalidation, useDepartments } from '../api/queries'
import { canRetry } from '../model/problems'
import { ActiveSwitch } from './ActiveSwitch'
import { CategoryDialog } from './CategoryDialog'
import { ConfirmDeactivateDialog } from './ConfirmDeactivateDialog'
import { useActiveToggle } from './useActiveToggle'

type DialogState = { mode: 'create' } | { mode: 'edit'; category: Category } | null

/** R3: every category (`include_inactive=true`) with its department, SLA and Active switch. */
export function CategoriesTable() {
  const { t } = useTranslation()
  const categories = useAllCategories()
  const departments = useDepartments()
  const reload = useConfigInvalidation().categories
  const [dialog, setDialog] = useState<DialogState>(null)
  const toggle = useActiveToggle<Category>((c, isActive) => updateCategory(c.id, { is_active: isActive }).then(reload), reload)

  const label = (c: Category) => categoryLabel(t, categories.data, c.id)
  const departmentName = (id: number) => {
    const d = departments.data?.find((x) => x.id === id)
    if (!d) return `#${id}`
    return d.is_active ? d.name : t('admin.categories.departmentInactive', { name: d.name })
  }

  const columns: CpColumn<Category>[] = [
    { key: 'order', header: t('admin.categories.order'), numeric: true, cell: (c) => c.sort_order },
    { key: 'code', header: t('admin.common.code'), cell: (c) => <span className="font-mono text-mono">{c.code}</span> },
    { key: 'name', header: t('admin.common.name'), cell: label },
    { key: 'department', header: t('admin.categories.department'), cell: (c) => departmentName(c.department_id) },
    {
      key: 'sla',
      header: t('admin.categories.sla'),
      numeric: true,
      align: 'end',
      cell: (c) => t('admin.categories.slaValue', { count: c.sla_hours }),
    },
    {
      key: 'active',
      header: t('admin.common.active'),
      cell: (c) => (
        <ActiveSwitch
          checked={c.is_active}
          label={t('admin.common.activeSwitch', { name: label(c) })}
          disabled={toggle.pendingId === c.id}
          onToggle={() => toggle.toggle(c)}
        />
      ),
    },
    {
      key: 'actions',
      header: t('admin.common.actions'),
      align: 'end',
      cell: (c) => (
        <CpButton
          size="dense"
          variant="ghost"
          icon={PencilSimple}
          disabled={!departments.data}
          aria-label={t('admin.common.editAria', { name: label(c) })}
          onClick={() => setDialog({ mode: 'edit', category: c })}
        >
          {t('admin.common.edit')}
        </CpButton>
      ),
    },
  ]

  const failed = categories.isError ? categories.error : departments.isError ? departments.error : null
  return (
    <section className="flex flex-col gap-4" aria-labelledby="admin-categories-title">
      <div className="flex items-center justify-between gap-4">
        <h2 id="admin-categories-title" className="text-h2 text-text">
          {t('admin.categories.title')}
        </h2>
        <CpButton icon={Plus} disabled={!departments.data} onClick={() => setDialog({ mode: 'create' })}>
          {t('admin.categories.new')}
        </CpButton>
      </div>
      {failed ? (
        <CpErrorState
          title={isProblemError(failed) ? failed.title : t('admin.common.loadFailed')}
          description={isProblemError(failed) ? failed.detail : undefined}
          onRetry={
            canRetry(failed)
              ? () => {
                  void categories.refetch()
                  void departments.refetch()
                }
              : undefined
          }
        />
      ) : categories.isPending || departments.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <span className="sr-only">{t('admin.common.loading')}</span>
          <CpSkeleton className="h-10 w-full" />
          <CpSkeleton className="h-10 w-full" />
        </div>
      ) : (
        <CpDataTable
          caption={t('admin.categories.caption')}
          columns={columns}
          rows={categories.data ?? []}
          getRowId={(c) => String(c.id)}
          empty={<CpEmptyState icon={Tag} title={t('admin.categories.emptyTitle')} help={t('admin.categories.emptyHelp')} />}
        />
      )}
      {dialog && departments.data ? (
        <CategoryDialog
          category={dialog.mode === 'edit' ? dialog.category : null}
          departments={departments.data}
          onClose={() => setDialog(null)}
        />
      ) : null}
      <ConfirmDeactivateDialog
        open={toggle.confirming !== null}
        onOpenChange={(o) => (o ? undefined : toggle.cancel())}
        title={t('admin.categories.confirmTitle', { name: toggle.confirming ? label(toggle.confirming) : '' })}
        body={t('admin.categories.confirmBody')}
        pending={toggle.pendingId !== null}
        notice={toggle.notice}
        waitSeconds={toggle.waitSeconds}
        onConfirm={() => void toggle.confirm()}
      />
    </section>
  )
}
