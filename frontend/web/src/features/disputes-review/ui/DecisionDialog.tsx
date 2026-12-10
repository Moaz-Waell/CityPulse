import { WarningCircle } from '@phosphor-icons/react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { ticketRef } from '@/entities/ticket'
import { useRetryCountdown } from '@/shared/api/retryWait'
import { cn, CpButton, CpDialog, toast } from '@/shared/design-system'
import type { Decision, DisputeItem } from '../api/disputesApi'
import { useDecision, useRefreshDisputes } from '../api/queries'
import { type DecisionProblem, describeDecisionProblem } from '../model/problems'

export const REASON_MAX = 500

const CHOICES: { value: Decision; labelKey: string; helpKey: string }[] = [
  { value: 'ACCEPT', labelKey: 'disputes.decision.accept', helpKey: 'disputes.decision.acceptHelp' },
  { value: 'REJECT', labelKey: 'disputes.decision.reject', helpKey: 'disputes.decision.rejectHelp' },
]

export interface DecisionDialogProps {
  dispute: DisputeItem
  open: boolean
  onOpenChange: (open: boolean) => void
}

/**
 * R6: Accept → reopen / Reject → close, each with its plain consequence; reason required
 * (1–500 after trim). Success → toast (Accept links to Triage → Reopened), list + badge refetch.
 */
export function DecisionDialog({ dispute, open, onOpenChange }: DecisionDialogProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const helpId = useId()
  const ref = ticketRef(dispute.ticket_id)
  const [decision, setDecision] = useState<Decision | null>(null)
  const [reason, setReason] = useState('')
  const [problem, setProblem] = useState<DecisionProblem | null>(null)
  const wait = useRetryCountdown()
  const mutation = useDecision(dispute.id, dispute.ticket_id)
  const refresh = useRefreshDisputes()
  const close = () => onOpenChange(false)
  const trimmed = reason.trim()
  const valid = decision !== null && trimmed.length >= 1 && trimmed.length <= REASON_MAX

  const submit = () => {
    if (!valid || decision === null) return
    setProblem(null)
    mutation.mutate(
      { decision, reason: trimmed },
      {
        onSuccess: () => {
          wait.reset()
          close()
          toast(
            decision === 'ACCEPT'
              ? {
                  tone: 'success',
                  title: t('disputes.decision.accepted', { ref }),
                  action: { label: t('disputes.decision.goToTriage'), onClick: () => void navigate('/triage?tab=reopened') },
                }
              : { tone: 'success', title: t('disputes.decision.rejected', { ref }) },
          )
        },
        onError: (error) => {
          const meaning = describeDecisionProblem(error)
          if (meaning.unavailable) wait.start(error)
          if (meaning.reload) {
            void refresh()
            close()
            toast({ tone: 'warning', title: meaning.key ? t(meaning.key) : (meaning.text ?? '') })
            return
          }
          setProblem(meaning)
        },
      },
    )
  }

  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('disputes.decision.title', { ref })}
      footer={
        <>
          <CpButton variant="secondary" onClick={close}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            data-testid="decision-submit"
            loading={mutation.isPending}
            disabled={!valid || wait.seconds > 0}
            onClick={submit}
          >
            {wait.seconds > 0 ? t('disputes.problems.wait', { seconds: wait.seconds }) : t('disputes.decision.submit')}
          </CpButton>
        </>
      }
    >
      <div data-testid="decision-dialog" className="flex flex-col gap-4">
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-label text-text">{t('disputes.decision.choice')}</legend>
          {CHOICES.map((choice) => {
            const choiceHelpId = `${helpId}-${choice.value}`
            return (
              <div
                key={choice.value}
                className={cn(
                  'flex flex-col gap-1 rounded-md border border-border p-3 hover:bg-surface-sunken',
                  decision === choice.value && 'border-primary bg-primary-subtle',
                )}
              >
                <label className="flex cursor-pointer items-center gap-3 text-label text-text">
                  <input
                    type="radio"
                    name="decision"
                    value={choice.value}
                    checked={decision === choice.value}
                    onChange={() => setDecision(choice.value)}
                    aria-describedby={choiceHelpId}
                    data-testid={`decision-${choice.value.toLowerCase()}`}
                    className="accent-primary"
                  />
                  {t(choice.labelKey)}
                </label>
                <p id={choiceHelpId} className="ps-6 text-caption text-text-muted">
                  {t(choice.helpKey)}
                </p>
              </div>
            )
          })}
        </fieldset>
        <label className="flex flex-col gap-1">
          <span className="text-label text-text">{t('disputes.decision.reason')}</span>
          <textarea
            dir="auto"
            data-testid="decision-reason"
            value={reason}
            required
            maxLength={REASON_MAX}
            rows={3}
            aria-describedby={helpId}
            onChange={(e) => setReason(e.target.value)}
            className="rounded-sm border border-border-strong bg-surface p-2 text-body text-text focus-visible:focus-ring"
          />
          <span className="flex justify-between gap-2 text-caption text-text-muted">
            <span id={helpId}>{t('disputes.decision.reasonHelp')}</span>
            <span className="tnum" aria-live="polite">
              {t('disputes.decision.counter', { count: reason.length })}
            </span>
          </span>
        </label>
        {problem ? (
          <p role="alert" data-testid="disputes-problem" className="flex items-start gap-2 text-body text-danger">
            <WarningCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
            <span>{problem.key ? t(problem.key, { seconds: wait.seconds }) : problem.text}</span>
          </p>
        ) : null}
      </div>
    </CpDialog>
  )
}
