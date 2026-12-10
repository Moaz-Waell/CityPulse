import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type TicketSeverity, TICKET_SEVERITIES, ticketRef, toSeverity } from '@/entities/ticket'
import { CpButton, CpDialog, toast } from '@/shared/design-system'
import { useTriageActions } from '../api/queries'
import type { TicketDetail } from '../api/triageApi'
import { ProblemNotice } from './ProblemNotice'
import { useActionProblem } from './useActionProblem'

export const NOTE_MAX = 500

export interface ActionDialogProps {
  ticket: TicketDetail
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** R2: severity (default the ticket's current one) + optional note (≤ 500, counter). */
export function TriageDialog({ ticket, open, onOpenChange }: ActionDialogProps) {
  const { t } = useTranslation()
  const ref = ticketRef(ticket.id)
  const [severity, setSeverity] = useState<TicketSeverity>(toSeverity(ticket.severity))
  const [note, setNote] = useState('')
  const close = () => onOpenChange(false)
  const { triage } = useTriageActions(ticket.id)
  const problem = useActionProblem(ticket.id, close)

  const submit = () => {
    const trimmed = note.trim()
    triage.mutate(trimmed ? { severity, note: trimmed } : { severity }, {
      onSuccess: () => {
        problem.onSuccess()
        close()
        toast({ tone: 'success', title: t('triage.triageDialog.done', { ref, severity: t(`civic.severity.${severity}`) }) })
      },
      onError: problem.onError,
    })
  }

  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('triage.triageDialog.title', { ref })}
      footer={
        <>
          <CpButton variant="secondary" onClick={close}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            data-testid="triage-submit"
            loading={triage.isPending}
            disabled={problem.waitSeconds > 0}
            onClick={submit}
          >
            {problem.waitSeconds > 0
              ? t('triage.problems.wait', { seconds: problem.waitSeconds })
              : t('triage.triageDialog.submit')}
          </CpButton>
        </>
      }
    >
      <form
        data-testid="triage-dialog"
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (problem.waitSeconds === 0 && !triage.isPending) submit()
        }}
      >
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-label text-text">{t('triage.triageDialog.severity')}</legend>
          <div className="flex gap-4">
            {TICKET_SEVERITIES.map((s) => (
              <label key={s} className="inline-flex items-center gap-2 text-body">
                <input
                  type="radio"
                  name="severity"
                  value={s}
                  checked={severity === s}
                  onChange={() => setSeverity(s)}
                  data-testid={`triage-severity-${s}`}
                  className="accent-primary"
                />
                {t(`civic.severity.${s}`)}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="flex flex-col gap-1">
          <span className="text-label text-text">{t('triage.triageDialog.note')}</span>
          <textarea
            dir="auto"
            data-testid="triage-note"
            value={note}
            maxLength={NOTE_MAX}
            rows={3}
            onChange={(e) => setNote(e.target.value)}
            className="rounded-sm border border-border-strong bg-surface p-2 text-body text-text focus-visible:focus-ring"
          />
          <span className="self-end text-caption text-text-muted tnum" aria-live="polite">
            {t('triage.triageDialog.counter', { count: note.length })}
          </span>
        </label>
        <ProblemNotice problem={problem.problem} waitSeconds={problem.waitSeconds} />
      </form>
    </CpDialog>
  )
}
