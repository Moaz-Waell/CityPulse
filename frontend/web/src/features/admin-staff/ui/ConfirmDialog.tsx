import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog } from '@/shared/design-system'
import type { Message } from '../model/problems'
import { Notice } from './FormBits'

export interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  /** What the action does (DESIGN_SYSTEM §8: say what it does). */
  body: string
  pending: boolean
  notice: Message | null
  waitSeconds: number
  onConfirm: () => void
  /** Button label; default "Deactivate". */
  confirmLabel?: string
}

/** Destructive confirm (deactivate a crew, remove a member). */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  body,
  pending,
  notice,
  waitSeconds,
  onConfirm,
  confirmLabel,
}: ConfirmDialogProps) {
  const { t } = useTranslation()
  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      description={body}
      footer={
        <>
          <CpButton variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            variant="danger"
            filled
            data-testid="confirm-action"
            loading={pending}
            disabled={waitSeconds > 0}
            onClick={onConfirm}
          >
            {waitSeconds > 0 ? t('admin.common.wait', { seconds: waitSeconds }) : (confirmLabel ?? t('admin.common.deactivate'))}
          </CpButton>
        </>
      }
    >
      <Notice message={notice} />
    </CpDialog>
  )
}
