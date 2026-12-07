import * as Dialog from '@radix-ui/react-dialog'
import { X } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { cn } from './cn'

export interface CpDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  children?: ReactNode
  /** Buttons, end-aligned. Put the single primary action last. */
  footer?: ReactNode
  className?: string
}

/** Modal dialog (Radix): radius lg, elevation e3, focus trapped, Esc closes. */
export function CpDialog({ open, onOpenChange, title, description, children, footer, className }: CpDialogProps) {
  const { t } = useTranslation()
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-scrim opacity-40" />
        <Dialog.Content
          className={cn(
            'fixed inset-0 z-40 m-auto h-fit w-full max-w-dialog',
            'flex flex-col gap-4 rounded-lg border border-border bg-surface-raised p-6 text-text shadow-e3',
            'focus-visible:focus-ring',
            className,
          )}
          {...(description ? {} : { 'aria-describedby': undefined })}
        >
          <div className="flex items-start justify-between gap-4">
            <Dialog.Title className="text-h3">{title}</Dialog.Title>
            <Dialog.Close
              className="inline-flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-surface-sunken"
              aria-label={t('common.close')}
            >
              <X size={16} aria-hidden />
            </Dialog.Close>
          </div>
          {description ? <Dialog.Description className="text-body text-text-muted">{description}</Dialog.Description> : null}
          {children}
          {footer ? <div className="flex justify-end gap-2">{footer}</div> : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
