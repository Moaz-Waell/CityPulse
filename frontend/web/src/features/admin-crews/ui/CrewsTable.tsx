import { PencilSimple, Plus, UsersThree } from '@phosphor-icons/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isProblemError } from '@/shared/api/problem'
import { type CpColumn, CpButton, CpDataTable, CpEmptyState, CpErrorState, CpSkeleton } from '@/shared/design-system'
import { type Crew, updateCrew } from '../api/crewsApi'
import { useCrewMembers, useCrews, useCrewsReload, useDepartments, useZones } from '../api/queries'
import { canRetry } from '../model/problems'
import { ActiveSwitch } from './ActiveSwitch'
import { ConfirmDialog } from './ConfirmDialog'
import { CrewDialog } from './CrewDialog'
import { MembersPanel } from './MembersPanel'
import { useActiveToggle } from './useActiveToggle'

type DialogState = { mode: 'create' } | { mode: 'edit'; crew: Crew } | null

/** Member count from the cached member list: "—" until the crew's members were opened (R1). */
function MemberCount({ crewId }: { crewId: number }) {
  const members = useCrewMembers(crewId, false)
  return <span className="tnum">{members.data ? members.data.length : '—'}</span>
}

const nameOf = (rows: readonly { id: number; name: string; is_active: boolean }[] | undefined, id: number) =>
  rows?.find((r) => r.id === id)

/** R1: crews list with zone, department, Active switch, member count, edit and members actions. */
export function CrewsTable() {
  const { t } = useTranslation()
  const crews = useCrews()
  const zones = useZones()
  const departments = useDepartments()
  const reload = useCrewsReload()
  const [dialog, setDialog] = useState<DialogState>(null)
  const [membersOf, setMembersOf] = useState<number | null>(null)
  const toggle = useActiveToggle<Crew>((c, isActive) => updateCrew(c.id, { is_active: isActive }).then(reload), reload)

  const columns = useMemo<CpColumn<Crew>[]>(() => {
    const label = (row: { name: string; is_active: boolean } | undefined, id: number) =>
      row ? (row.is_active ? row.name : t('admin.crews.inactiveOption', { name: row.name })) : `#${id}`
    return [
      { key: 'name', header: t('admin.common.name'), cell: (c) => c.name },
      {
        key: 'zone',
        header: t('admin.crews.zone'),
        cell: (c) => label(nameOf(zones.data, c.zone_id), c.zone_id),
      },
      {
        key: 'department',
        header: t('admin.crews.department'),
        cell: (c) => label(nameOf(departments.data, c.department_id), c.department_id),
      },
      {
        key: 'active',
        header: t('admin.common.active'),
        cell: (c) => (
          <ActiveSwitch
            checked={c.is_active}
            label={t('admin.common.activeSwitch', { name: c.name })}
            disabled={toggle.pendingId === c.id}
            onToggle={() => toggle.toggle(c)}
          />
        ),
      },
      {
        key: 'members',
        header: t('admin.crews.memberCount'),
        align: 'end',
        cell: (c) => <MemberCount crewId={c.id} />,
      },
      {
        key: 'actions',
        header: t('admin.common.actions'),
        align: 'end',
        cell: (c) => (
          <span className="inline-flex gap-1">
            <CpButton
              size="dense"
              variant="ghost"
              icon={UsersThree}
              aria-label={t('admin.crews.membersAria', { name: c.name })}
              onClick={() => setMembersOf(c.id)}
            >
              {t('admin.crews.members.button')}
            </CpButton>
            <CpButton
              size="dense"
              variant="ghost"
              icon={PencilSimple}
              aria-label={t('admin.common.editAria', { name: c.name })}
              onClick={() => setDialog({ mode: 'edit', crew: c })}
            >
              {t('admin.common.edit')}
            </CpButton>
          </span>
        ),
      },
    ]
  }, [departments.data, t, toggle, zones.data])

  const openCrew = crews.data?.find((c) => c.id === membersOf) ?? null
  const ready = !zones.isPending && !departments.isPending

  return (
    <section className="flex flex-col gap-4" aria-labelledby="admin-crews-title">
      <div className="flex items-center justify-between gap-4">
        <h2 id="admin-crews-title" className="text-h2 text-text">
          {t('admin.crews.title')}
        </h2>
        <CpButton icon={Plus} disabled={!ready} onClick={() => setDialog({ mode: 'create' })}>
          {t('admin.crews.new')}
        </CpButton>
      </div>
      {crews.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-2">
          <span className="sr-only">{t('admin.common.loading')}</span>
          <CpSkeleton className="h-10 w-full" />
          <CpSkeleton className="h-10 w-full" />
        </div>
      ) : crews.isError ? (
        <CpErrorState
          title={isProblemError(crews.error) ? crews.error.title : t('admin.common.loadFailed')}
          description={isProblemError(crews.error) ? crews.error.detail : undefined}
          onRetry={canRetry(crews.error) ? () => void crews.refetch() : undefined}
        />
      ) : (
        <CpDataTable
          caption={t('admin.crews.caption')}
          columns={columns}
          rows={crews.data}
          getRowId={(c) => String(c.id)}
          empty={<CpEmptyState icon={UsersThree} title={t('admin.crews.emptyTitle')} help={t('admin.crews.emptyHelp')} />}
        />
      )}
      {dialog ? (
        <CrewDialog
          crew={dialog.mode === 'edit' ? dialog.crew : null}
          zones={zones.data ?? []}
          departments={departments.data ?? []}
          onClose={() => setDialog(null)}
        />
      ) : null}
      {openCrew ? <MembersPanel crew={openCrew} onClose={() => setMembersOf(null)} /> : null}
      <ConfirmDialog
        open={toggle.confirming !== null}
        onOpenChange={(o) => (o ? undefined : toggle.cancel())}
        title={t('admin.crews.confirmTitle', {
          name: toggle.confirming?.name ?? '',
        })}
        body={t('admin.crews.confirmBody')}
        pending={toggle.pendingId !== null}
        notice={toggle.notice}
        waitSeconds={toggle.waitSeconds}
        onConfirm={() => void toggle.confirm()}
      />
    </section>
  )
}
