import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog } from '@/shared/design-system'
import type { Message } from '../model/problems'
import { Notice } from './FormBits'

export interface ConfirmDeactivateDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  /** What deactivating hides (DESIGN_SYSTEM §8: say what it does). */
  body: string
  pending: boolean
  notice: Message | null
  waitSeconds: number
  onConfirm: () => void
}

export function ConfirmDeactivateDialog({
  open,
  onOpenChange,
  title,
  body,
  pending,
  notice,
  waitSeconds,
  onConfirm,
}: ConfirmDeactivateDialogProps) {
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
            data-testid="confirm-deactivate"
            loading={pending}
            disabled={waitSeconds > 0}
            onClick={onConfirm}
          >
            {waitSeconds > 0 ? t('admin.common.wait', { seconds: waitSeconds }) : t('admin.common.deactivate')}
          </CpButton>
        </>
      }
    >
      <Notice message={notice} />
    </CpDialog>
  )
}
