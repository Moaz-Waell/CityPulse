import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type CrewGroup, orderCrewsForTicket } from '@/entities/crew'
import { ticketRef } from '@/entities/ticket'
import { currentCrewId } from '@/entities/workOrder'
import { cn, CpButton, CpDialog, CpSkeleton, toast } from '@/shared/design-system'
import { useCrews, useTriageActions } from '../api/queries'
import type { Category, Zone } from '../api/triageApi'
import { zoneLabel } from '../model/labels'
import { ProblemNotice } from './ProblemNotice'
import type { ActionDialogProps } from './TriageDialog'
import { useActionProblem } from './useActionProblem'

const GROUP_KEYS: Record<CrewGroup | 'inactive', string> = {
  suggested: 'triage.assignDialog.suggested',
  department: 'triage.assignDialog.department',
  other: 'triage.assignDialog.other',
  inactive: 'triage.assignDialog.inactive',
}

export interface AssignDialogProps extends ActionDialogProps {
  categories: readonly Category[] | undefined
  zones: readonly Zone[] | undefined
}

/**
 * R3: crews of the category's department in the ticket's zone first ("Suggested"), then the
 * department elsewhere, then the rest; inactive crews disabled. On an ASSIGNED ticket the
 * current crew (ACTIVE work order) is marked "Current" and cannot be picked again.
 */
export function AssignDialog({ ticket, open, onOpenChange, categories, zones }: AssignDialogProps) {
  const { t } = useTranslation()
  const ref = ticketRef(ticket.id)
  const reassign = ticket.status === 'ASSIGNED'
  const [crewId, setCrewId] = useState<number | null>(null)
  const close = () => onOpenChange(false)
  const crews = useCrews(open)
  const { assign } = useTriageActions(ticket.id)
  const problem = useActionProblem(ticket.id, close)
  const current = currentCrewId(ticket.work_order)
  const departmentId = categories?.find((c) => c.id === ticket.category_id)?.department_id ?? null

  const ordered = useMemo(
    () => orderCrewsForTicket(crews.data ?? [], departmentId, ticket.zone_id),
    [crews.data, departmentId, ticket.zone_id],
  )
  // Active crews by group (helper order), then every inactive crew in its own section.
  const groups = (['suggested', 'department', 'other', 'inactive'] as const)
    .map((group) => ({
      group,
      items: ordered.filter((o) => (group === 'inactive' ? !o.assignable : o.assignable && o.group === group)),
    }))
    .filter((g) => g.items.length > 0)

  const submit = () => {
    const crew = crews.data?.find((c) => c.id === crewId)
    if (!crew) return
    problem.clear()
    assign.mutate(
      { crew_id: crew.id },
      {
        onSuccess: () => {
          problem.onSuccess()
          close()
          toast({ tone: 'success', title: t('triage.assignDialog.done', { crew: crew.name }) })
        },
        onError: problem.onError,
      },
    )
  }

  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t(reassign ? 'triage.assignDialog.titleReassign' : 'triage.assignDialog.title', { ref })}
      footer={
        <>
          <CpButton variant="secondary" onClick={close}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            data-testid="assign-submit"
            loading={assign.isPending}
            disabled={crewId === null || problem.waitSeconds > 0}
            onClick={submit}
          >
            {problem.waitSeconds > 0
              ? t('triage.problems.wait', { seconds: problem.waitSeconds })
              : t(reassign ? 'triage.assignDialog.submitReassign' : 'triage.assignDialog.submit')}
          </CpButton>
        </>
      }
    >
      <div data-testid="assign-dialog" className="flex max-h-96 flex-col gap-4 overflow-y-auto">
        {crews.isPending ? (
          <div aria-busy="true" className="flex flex-col gap-2">
            <span className="sr-only">{t('triage.assignDialog.loading')}</span>
            <CpSkeleton className="h-10 w-full" />
            <CpSkeleton className="h-10 w-full" />
          </div>
        ) : ordered.length === 0 ? (
          <p className="text-body text-text-muted">{t('triage.assignDialog.noCrews')}</p>
        ) : (
          groups.map(({ group, items }) => (
            <fieldset key={group} className="flex flex-col gap-1">
              <legend className="mb-1 text-caption text-text-muted">{t(GROUP_KEYS[group])}</legend>
              {items.map(({ crew, group: g, assignable }) => {
                const isCurrent = crew.id === current
                const disabled = !assignable || isCurrent
                return (
                  <label
                    key={crew.id}
                    data-testid={`assign-crew-${crew.id}`}
                    data-group={g}
                    className={cn(
                      'flex h-10 items-center gap-3 rounded-sm border border-border px-3 text-body',
                      disabled ? 'cursor-not-allowed text-text-muted' : 'cursor-pointer hover:bg-surface-sunken',
                      crewId === crew.id && 'border-primary bg-primary-subtle',
                    )}
                  >
                    <input
                      type="radio"
                      name="crew"
                      value={crew.id}
                      checked={crewId === crew.id}
                      disabled={disabled}
                      onChange={() => setCrewId(crew.id)}
                      className="accent-primary"
                    />
                    <span className="flex-1 truncate">{crew.name}</span>
                    <span className="text-caption text-text-muted">{zoneLabel(t, zones, crew.zone_id)}</span>
                    {g === 'suggested' && assignable ? <Tag tone="primary">{t('triage.assignDialog.suggested')}</Tag> : null}
                    {isCurrent ? <Tag tone="muted">{t('triage.assignDialog.current')}</Tag> : null}
                    {!assignable ? <Tag tone="muted">{t('triage.assignDialog.inactive')}</Tag> : null}
                  </label>
                )
              })}
            </fieldset>
          ))
        )}
        <ProblemNotice problem={problem.problem} waitSeconds={problem.waitSeconds} />
      </div>
    </CpDialog>
  )
}

function Tag({ tone, children }: { tone: 'primary' | 'muted'; children: string }) {
  return (
    <span
      className={cn(
        'rounded-xs px-2 py-0.5 text-caption whitespace-nowrap',
        tone === 'primary' ? 'bg-primary-subtle text-primary' : 'bg-surface-sunken text-text-muted',
      )}
    >
      {children}
    </span>
  )
}
