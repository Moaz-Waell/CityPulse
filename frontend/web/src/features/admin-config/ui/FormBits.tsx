import { WarningCircle } from '@phosphor-icons/react'
import type { InputHTMLAttributes, ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { cn } from '@/shared/design-system'
import type { Message } from '../model/problems'
import { messageText } from './messages'

export const INPUT_CLASS =
  'h-10 w-full rounded-sm border border-border-strong bg-surface px-3 text-body text-text aria-[invalid=true]:border-danger'

export interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> {
  id: string
  label: string
  hint?: string
  /** Client check (i18n key) or server message. */
  error?: Message | null
  mono?: boolean
}

/** Label + input + hint + error, wired with `aria-describedby` / `aria-invalid`. */
export function TextField({ id, label, hint, error, mono, className, ...input }: TextFieldProps) {
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-label text-text">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={[hintId, errorId].filter(Boolean).join(' ') || undefined}
        className={cn(INPUT_CLASS, mono && 'font-mono text-mono', className)}
        {...input}
      />
      {hint ? (
        <p id={hintId} className="text-caption text-text-muted">
          {hint}
        </p>
      ) : null}
      <FieldError id={errorId} message={error ?? null} />
    </div>
  )
}

export function FieldError({ id, message }: { id?: string; message: Message | null }) {
  const { t } = useTranslation()
  if (!message) return null
  return (
    <p id={id} data-testid={id} className="flex items-start gap-1 text-caption text-danger">
      <WarningCircle size={14} className="mt-0.5 shrink-0" aria-hidden />
      <span>{messageText(t, message)}</span>
    </p>
  )
}

/** Dialog-level message (not tied to a field). */
export function Notice({ message }: { message: Message | null }) {
  const { t } = useTranslation()
  if (!message) return null
  return (
    <p role="alert" data-testid="config-notice" className="flex items-start gap-2 text-body text-danger">
      <WarningCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
      <span>{messageText(t, message)}</span>
    </p>
  )
}

export function ReadOnlyField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-label text-text">{label}</span>
      <span className="font-mono text-mono text-text-muted">{children}</span>
    </div>
  )
}
