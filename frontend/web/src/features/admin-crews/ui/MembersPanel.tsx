import { Crown, Info, Trash, UsersThree } from '@phosphor-icons/react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { isProblemError } from '@/shared/api/problem'
import { CpButton, CpDrawer, CpEmptyState, CpErrorState, CpSkeleton, toast } from '@/shared/design-system'
import { formatDateTime } from '@/shared/lib/format'
import type { Crew, CrewMember } from '../api/crewsApi'
import { useCrewMembers, useCrewsReload, useMemberMutations, useWorkers } from '../api/queries'
import { canRetry } from '../model/problems'
import { selectableWorkers } from '../model/workers'
import { ActiveSwitch } from './ActiveSwitch'
import { AddMemberPicker } from './AddMemberPicker'
import { ConfirmDialog } from './ConfirmDialog'
import { Notice } from './FormBits'
import { useCrewProblem } from './useCrewProblem'

export interface MembersPanelProps {
  crew: Crew
  onClose: () => void
}

/**
 * R2 members drawer: list (name, "Lead" badge, joined date), add from active WORKER staff, lead
 * toggle (POST again with the new `is_lead`), remove (confirm → DELETE). An inactive crew takes
 * no new workers ("Add worker" disabled; a `CREW_INACTIVE` answer shows inline).
 */
export function MembersPanel({ crew, onClose }: MembersPanelProps) {
  const { t, i18n } = useTranslation()
  const locale = i18n.language === 'ar' ? 'ar-EG' : 'en-GB'
  const members = useCrewMembers(crew.id)
  const workers = useWorkers(crew.is_active)
  const { put, remove, reload } = useMemberMutations(crew.id)
  const reloadCrews = useCrewsReload()
  const [removing, setRemoving] = useState<CrewMember | null>(null)
  const [leadPending, setLeadPending] = useState<string | null>(null)

  const reloadAll = useCallback(() => Promise.all([reload(), reloadCrews()]), [reload, reloadCrews])
  const noop = useCallback(() => undefined, [])
  const closeRemove = useCallback(() => setRemoving(null), [])
  const panelProblem = useCrewProblem([], noop, reloadAll)
  const removeProblem = useCrewProblem([], closeRemove, reloadAll)

  const options = useMemo(() => selectableWorkers(workers.data ?? [], members.data ?? []), [workers.data, members.data])

  const add = (worker: { userId: string; fullName: string }, isLead: boolean, reset: () => void) => {
    panelProblem.clear()
    put.mutate(
      {
        user_id: worker.userId,
        display_name: worker.fullName,
        is_lead: isLead,
      },
      {
        onSuccess: () => {
          panelProblem.onSuccess()
          reset()
          toast({
            tone: 'success',
            title: t('admin.crews.members.added', {
              name: worker.fullName,
              crew: crew.name,
            }),
          })
        },
        onError: panelProblem.onError,
      },
    )
  }

  const toggleLead = (m: CrewMember) => {
    panelProblem.clear()
    setLeadPending(m.user_id)
    put.mutate(
      { user_id: m.user_id, display_name: m.display_name, is_lead: !m.is_lead },
      {
        onSuccess: () => {
          panelProblem.onSuccess()
          toast({
            tone: 'success',
            title: t(m.is_lead ? 'admin.crews.members.leadOff' : 'admin.crews.members.leadOn', { name: m.display_name }),
          })
        },
        onError: panelProblem.onError,
        onSettled: () => setLeadPending(null),
      },
    )
  }

  const confirmRemove = () => {
    if (!removing) return
    const m = removing
    remove.mutate(m.user_id, {
      onSuccess: () => {
        removeProblem.onSuccess()
        setRemoving(null)
        toast({
          tone: 'success',
          title: t('admin.crews.members.removed', {
            name: m.display_name,
            crew: crew.name,
          }),
        })
      },
      onError: removeProblem.onError,
    })
  }

  return (
    <CpDrawer
      open
      onOpenChange={(o) => (o ? undefined : onClose())}
      title={t('admin.crews.members.title', { name: crew.name })}
      description={t('admin.crews.members.hint')}
    >
      <div className="flex flex-col gap-4">
        {members.isPending ? (
          <div aria-busy="true" className="flex flex-col gap-2">
            <span className="sr-only">{t('admin.common.loading')}</span>
            <CpSkeleton className="h-10 w-full" />
          </div>
        ) : members.isError ? (
          <CpErrorState
            title={isProblemError(members.error) ? members.error.title : t('admin.common.loadFailed')}
            description={isProblemError(members.error) ? members.error.detail : undefined}
            onRetry={canRetry(members.error) ? () => void members.refetch() : undefined}
          />
        ) : members.data.length === 0 ? (
          <CpEmptyState icon={UsersThree} title={t('admin.crews.members.emptyTitle')} help={t('admin.crews.members.emptyHelp')} />
        ) : (
          <ul
            aria-label={t('admin.crews.members.listLabel', { name: crew.name })}
            className="flex flex-col rounded-md border border-border"
          >
            {members.data.map((m) => (
              <li key={m.user_id} className="flex items-center gap-3 border-b border-border px-3 py-2 last:border-b-0">
                <div className="flex min-w-0 flex-1 flex-col">
                  <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-body text-text">
                    <span className="break-words">{m.display_name}</span>
                    {m.is_lead ? (
                      <span className="inline-flex items-center gap-1 rounded-xs bg-primary-subtle px-2 py-0.5 text-label text-primary">
                        <Crown size={14} weight="fill" aria-hidden />
                        {t('admin.crews.members.lead')}
                      </span>
                    ) : null}
                  </span>
                  <span className="tnum text-caption text-text-muted">
                    {t('admin.crews.members.joined', {
                      date: formatDateTime(m.joined_at, locale),
                    })}
                  </span>
                </div>
                <ActiveSwitch
                  checked={m.is_lead}
                  label={t('admin.crews.members.leadSwitch', {
                    name: m.display_name,
                  })}
                  disabled={leadPending === m.user_id || panelProblem.waitSeconds > 0}
                  onToggle={() => toggleLead(m)}
                />
                <CpButton
                  size="dense"
                  variant="ghost"
                  icon={Trash}
                  aria-label={t('admin.crews.members.removeAria', {
                    name: m.display_name,
                  })}
                  onClick={() => {
                    removeProblem.clear()
                    setRemoving(m)
                  }}
                >
                  {t('admin.crews.members.remove')}
                </CpButton>
              </li>
            ))}
          </ul>
        )}

        <h3 className="text-h3 text-text">{t('admin.crews.members.add')}</h3>
        {!crew.is_active ? (
          <p className="flex items-start gap-2 text-body text-text-muted" data-testid="crew-inactive-note">
            <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
            {t('admin.crews.members.inactiveCrew')}
          </p>
        ) : workers.isPending ? (
          <CpSkeleton className="h-10 w-full" />
        ) : workers.isError ? (
          <CpErrorState
            title={t('admin.crews.members.workersFailed')}
            onRetry={canRetry(workers.error) ? () => void workers.refetch() : undefined}
          />
        ) : options.length === 0 && !members.isPending ? (
          <p className="text-body text-text-muted">{t('admin.crews.members.noWorkers')}</p>
        ) : (
          <AddMemberPicker
            options={options}
            pending={put.isPending && leadPending === null}
            waitSeconds={panelProblem.waitSeconds}
            onAdd={add}
          />
        )}
        <Notice message={panelProblem.notice} />
      </div>
      <ConfirmDialog
        open={removing !== null}
        onOpenChange={(o) => (o ? undefined : setRemoving(null))}
        title={t('admin.crews.members.removeTitle', {
          name: removing?.display_name ?? '',
          crew: crew.name,
        })}
        body={t('admin.crews.members.removeBody')}
        confirmLabel={t('admin.crews.members.remove')}
        pending={remove.isPending}
        notice={removeProblem.notice}
        waitSeconds={removeProblem.waitSeconds}
        onConfirm={confirmRemove}
      />
    </CpDrawer>
  )
}
