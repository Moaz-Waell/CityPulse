import * as Dialog from '@radix-ui/react-dialog'
import { X } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { cn } from './cn'

export interface CpDrawerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  children?: ReactNode
  footer?: ReactNode
  className?: string
}

/** Side panel on the inline-end edge (right in LTR, left in RTL), e.g. the alert drawer. */
export function CpDrawer({ open, onOpenChange, title, description, children, footer, className }: CpDrawerProps) {
  const { t } = useTranslation()
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-scrim opacity-40" />
        <Dialog.Content
          className={cn(
            'fixed inset-y-0 inset-e-0 z-40 flex w-full max-w-drawer flex-col border-s border-border bg-surface-raised text-text shadow-e3',
            'transition-transform duration-base ease-standard',
            className,
          )}
          {...(description ? {} : { 'aria-describedby': undefined })}
        >
          <div className="flex h-12 items-center justify-between gap-4 border-b border-border px-4">
            <Dialog.Title className="text-h3">{title}</Dialog.Title>
            <Dialog.Close
              className="inline-flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-surface-sunken"
              aria-label={t('common.close')}
            >
              <X size={16} aria-hidden />
            </Dialog.Close>
          </div>
          {description ? (
            <Dialog.Description className="px-4 pt-3 text-body text-text-muted">{description}</Dialog.Description>
          ) : null}
          <div className="flex-1 overflow-y-auto p-4">{children}</div>
          {footer ? <div className="flex justify-end gap-2 border-t border-border p-4">{footer}</div> : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
