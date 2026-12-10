import * as Toast from '@radix-ui/react-toast'
import { CheckCircle, Info, Siren, Warning, X } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { create } from 'zustand'
import { cn } from './cn'

export type CpToastTone = 'info' | 'success' | 'warning' | 'emergency'

export interface CpToastAction {
  label: string
  /** Runs before the toast closes. The toaster sits outside the router: pass a captured `navigate`. */
  onClick: () => void
}

export interface CpToastMessage {
  id: number
  title: string
  description?: string
  tone: CpToastTone
  /** One optional action (e.g. "Review", "Go to Triage"). */
  action?: CpToastAction
}

/** 4 s; emergency toasts never auto-dismiss (DESIGN_SYSTEM §6). */
export const TOAST_DURATION_MS = 4000

interface ToastState {
  current: CpToastMessage | null
  show: (toast: Omit<CpToastMessage, 'id'>) => void
  dismiss: () => void
}

let nextId = 1

/** Max one toast at a time: a new toast replaces the current one. */
export const useToastStore = create<ToastState>()((set) => ({
  current: null,
  show: (toast) => set({ current: { ...toast, id: nextId++ } }),
  dismiss: () => set({ current: null }),
}))

export const toast = (t: Omit<CpToastMessage, 'id'>) => useToastStore.getState().show(t)

const TONE = {
  info: { icon: Info, className: 'text-info' },
  success: { icon: CheckCircle, className: 'text-success' },
  warning: { icon: Warning, className: 'text-warning' },
  emergency: { icon: Siren, className: 'text-emergency' },
} as const

/** Mount once (providers.tsx). Renders bottom-end. */
export function CpToaster({ children }: { children?: ReactNode }) {
  const { t } = useTranslation()
  const current = useToastStore((s) => s.current)
  const dismiss = useToastStore((s) => s.dismiss)
  const tone = current ? TONE[current.tone] : null
  return (
    <Toast.Provider swipeDirection="right" duration={TOAST_DURATION_MS}>
      {children}
      {current && tone ? (
        <Toast.Root
          key={current.id}
          open
          onOpenChange={(open) => !open && dismiss()}
          duration={current.tone === 'emergency' ? Number.POSITIVE_INFINITY : TOAST_DURATION_MS}
          data-tone={current.tone}
          className={cn(
            'flex w-full items-start gap-3 rounded-md border bg-surface-raised p-4 text-text shadow-e2',
            current.tone === 'emergency' ? 'border-emergency' : 'border-border',
          )}
        >
          <tone.icon size={20} weight="fill" className={tone.className} aria-hidden />
          <div className="flex flex-1 flex-col gap-1">
            <Toast.Title className="text-label">{current.title}</Toast.Title>
            {current.description ? (
              <Toast.Description className="text-caption text-text-muted">{current.description}</Toast.Description>
            ) : null}
          </div>
          {current.action ? (
            <Toast.Action
              altText={current.action.label}
              onClick={current.action.onClick}
              className="inline-flex h-8 items-center rounded-sm px-3 text-label text-primary hover:bg-surface-sunken"
            >
              {current.action.label}
            </Toast.Action>
          ) : null}
          <Toast.Close
            className="inline-flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-surface-sunken"
            aria-label={t('common.close')}
          >
            <X size={16} aria-hidden />
          </Toast.Close>
        </Toast.Root>
      ) : null}
      <Toast.Viewport className="fixed bottom-6 inset-e-6 z-50 flex w-full max-w-drawer flex-col gap-2 outline-none" />
    </Toast.Provider>
  )
}
