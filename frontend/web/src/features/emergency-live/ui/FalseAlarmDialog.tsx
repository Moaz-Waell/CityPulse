import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog } from '@/shared/design-system'

export const REASON_MAX = 500

export interface FalseAlarmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onSubmit: (reason: string) => void
  pending: boolean
}

/** False alarm (R5, §19.5): `{reason}` required, 1–500 characters. */
export function FalseAlarmDialog({ open, onOpenChange, onSubmit, pending }: FalseAlarmDialogProps) {
  const { t } = useTranslation()
  const [reason, setReason] = useState('')
  const [showErrors, setShowErrors] = useState(false)
  const trimmed = reason.trim()
  const invalid = trimmed.length === 0 || trimmed.length > REASON_MAX
  const submit = () => {
    if (invalid) {
      setShowErrors(true)
      return
    }
    onSubmit(trimmed)
  }
  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('dispatcher.falseAlarm.title')}
      description={t('dispatcher.falseAlarm.description')}
      footer={
        <>
          <CpButton variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </CpButton>
          <CpButton variant="danger" filled onClick={submit} loading={pending} data-testid="false-alarm-submit">
            {t('dispatcher.falseAlarm.submit')}
          </CpButton>
        </>
      }
    >
      <div className="flex flex-col gap-1">
        <label htmlFor="false-alarm-reason" className="text-label text-text">
          {t('dispatcher.falseAlarm.reason')}
        </label>
        <textarea
          id="false-alarm-reason"
          rows={3}
          maxLength={REASON_MAX}
          value={reason}
          required
          aria-invalid={showErrors && invalid}
          aria-describedby={showErrors && invalid ? 'false-alarm-error' : undefined}
          onChange={(e) => setReason(e.target.value)}
          className="w-full rounded-sm border border-border-strong bg-surface p-3 text-body text-text focus-visible:focus-ring"
        />
        {showErrors && invalid ? (
          <p id="false-alarm-error" role="alert" className="text-caption text-danger">
            {t('dispatcher.falseAlarm.reasonRequired')}
          </p>
        ) : null}
      </div>
    </CpDialog>
  )
}
