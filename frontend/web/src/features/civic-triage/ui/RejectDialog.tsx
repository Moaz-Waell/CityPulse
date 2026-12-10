import { XCircle } from '@phosphor-icons/react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ticketRef } from '@/entities/ticket'
import { CpButton, CpDialog, toast } from '@/shared/design-system'
import { useTriageActions } from '../api/queries'
import { ProblemNotice } from './ProblemNotice'
import { type ActionDialogProps, NOTE_MAX } from './TriageDialog'
import { useActionProblem } from './useActionProblem'

/** R2: reason required (1–500 after trim); destructive confirm (filled danger button). */
export function RejectDialog({ ticket, open, onOpenChange }: ActionDialogProps) {
  const { t } = useTranslation()
  const ref = ticketRef(ticket.id)
  const helpId = useId()
  const [reason, setReason] = useState('')
  const close = () => onOpenChange(false)
  const { reject } = useTriageActions(ticket.id)
  const problem = useActionProblem(ticket.id, close)
  const trimmed = reason.trim()
  const valid = trimmed.length >= 1 && trimmed.length <= NOTE_MAX

  const submit = () => {
    if (!valid) return
    reject.mutate(
      { reason: trimmed },
      {
        onSuccess: () => {
          problem.onSuccess()
          close()
          toast({ tone: 'success', title: t('triage.rejectDialog.done', { ref }) })
        },
        onError: problem.onError,
      },
    )
  }

  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('triage.rejectDialog.title', { ref })}
      description={t('triage.rejectDialog.description')}
      footer={
        <>
          <CpButton variant="secondary" onClick={close}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            variant="danger"
            filled
            icon={XCircle}
            data-testid="reject-submit"
            loading={reject.isPending}
            disabled={!valid || problem.waitSeconds > 0}
            onClick={submit}
          >
            {problem.waitSeconds > 0
              ? t('triage.problems.wait', { seconds: problem.waitSeconds })
              : t('triage.rejectDialog.submit')}
          </CpButton>
        </>
      }
    >
      <div data-testid="reject-dialog" className="flex flex-col gap-4">
        <label className="flex flex-col gap-1">
          <span className="text-label text-text">{t('triage.rejectDialog.reason')}</span>
          <textarea
            dir="auto"
            data-testid="reject-reason"
            value={reason}
            required
            maxLength={NOTE_MAX}
            rows={3}
            aria-describedby={helpId}
            onChange={(e) => setReason(e.target.value)}
            className="rounded-sm border border-border-strong bg-surface p-2 text-body text-text focus-visible:focus-ring"
          />
          <span className="flex justify-between gap-2 text-caption text-text-muted">
            <span id={helpId}>{t('triage.rejectDialog.reasonHelp')}</span>
            <span className="tnum" aria-live="polite">
              {t('triage.rejectDialog.counter', { count: reason.length })}
            </span>
          </span>
        </label>
        <ProblemNotice problem={problem.problem} waitSeconds={problem.waitSeconds} />
      </div>
    </CpDialog>
  )
}
