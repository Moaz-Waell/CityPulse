import { PencilSimple, Plus, Buildings } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isProblemError } from '@/shared/api/problem'
import { type CpColumn, CpButton, CpDataTable, CpEmptyState, CpErrorState, CpSkeleton } from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import { type Department, updateDepartment } from '../api/adminConfigApi'
import { useConfigInvalidation, useDepartments } from '../api/queries'
import { canRetry } from '../model/problems'
import { ActiveSwitch } from './ActiveSwitch'
import { ConfirmDeactivateDialog } from './ConfirmDeactivateDialog'
import { DepartmentDialog } from './DepartmentDialog'
import { useActiveToggle } from './useActiveToggle'

type DialogState = { mode: 'create' } | { mode: 'edit'; department: Department } | null

/** R2: departments list, create / edit dialogs, Active switch with confirm. */
export function DepartmentsTable() {
  const { t, i18n } = useTranslation()
  const departments = useDepartments()
  const reload = useConfigInvalidation().departments
  const [dialog, setDialog] = useState<DialogState>(null)
  const toggle = useActiveToggle<Department>((d, isActive) => updateDepartment(d.id, { is_active: isActive }).then(reload), reload)

  const columns = useMemo<CpColumn<Department>[]>(
    () => [
      { key: 'code', header: t('admin.common.code'), cell: (d) => <span className="font-mono text-mono">{d.code}</span> },
      { key: 'name', header: t('admin.common.name'), cell: (d) => d.name },
      {
        key: 'active',
        header: t('admin.common.active'),
        cell: (d) => (
          <ActiveSwitch
            checked={d.is_active}
            label={t('admin.common.activeSwitch', { name: d.name })}
            disabled={toggle.pendingId === d.id}
            onToggle={() => toggle.toggle(d)}
          />
        ),
      },
      {
        key: 'created',
        header: t('admin.common.created'),
        cell: (d) => <span className="tnum">{formatDateTime(d.created_at, i18n.language === 'ar' ? 'ar-EG' : 'en-GB')}</span>,
      },
      {
        key: 'actions',
        header: t('admin.common.actions'),
        align: 'end',
        cell: (d) => (
          <CpButton
            size="dense"
            variant="ghost"
            icon={PencilSimple}
            aria-label={t('admin.common.editAria', { name: d.name })}
            onClick={() => setDialog({ mode: 'edit', department: d })}
          >
            {t('admin.common.edit')}
          </CpButton>
        ),
      },
    ],
    [i18n.language, t, toggle],
  )

  return (
    <section className="flex flex-col gap-4" aria-labelledby="admin-departments-title">
      <div className="flex items-center justify-between gap-4">
        <h2 id="admin-departments-title" className="text-h2 text-text">
          {t('admin.departments.title')}
        </h2>
        <CpButton icon={Plus} onClick={() => setDialog({ mode: 'create' })}>
          {t('admin.departments.new')}
        </CpButton>
      </div>
      {departments.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <span className="sr-only">{t('admin.common.loading')}</span>
          <CpSkeleton className="h-10 w-full" />
          <CpSkeleton className="h-10 w-full" />
        </div>
      ) : departments.isError ? (
        <CpErrorState
          title={isProblemError(departments.error) ? departments.error.title : t('admin.common.loadFailed')}
          description={isProblemError(departments.error) ? departments.error.detail : undefined}
          onRetry={canRetry(departments.error) ? () => void departments.refetch() : undefined}
        />
      ) : (
        <CpDataTable
          caption={t('admin.departments.caption')}
          columns={columns}
          rows={departments.data}
          getRowId={(d) => String(d.id)}
          empty={<CpEmptyState icon={Buildings} title={t('admin.departments.emptyTitle')} help={t('admin.departments.emptyHelp')} />}
        />
      )}
      {dialog ? (
        <DepartmentDialog department={dialog.mode === 'edit' ? dialog.department : null} onClose={() => setDialog(null)} />
      ) : null}
      <ConfirmDeactivateDialog
        open={toggle.confirming !== null}
        onOpenChange={(o) => (o ? undefined : toggle.cancel())}
        title={t('admin.departments.confirmTitle', { name: toggle.confirming?.name ?? '' })}
        body={t('admin.departments.confirmBody')}
        pending={toggle.pendingId !== null}
        notice={toggle.notice}
        waitSeconds={toggle.waitSeconds}
        onConfirm={() => void toggle.confirm()}
      />
    </section>
  )
}
