import { isProblemError } from '@/shared/api/problem'

/** A message: an i18n key, or the server's plain-language text. */
export type Message = { key: string } | { text: string }

/** What a failed staff write means for the dialog (R5). */
export interface StaffProblem {
  /** Messages shown under a form field, keyed by the request field name (`full_name`, `phone_number`, `role`). */
  fields: Record<string, Message>
  /** One message for the whole dialog, or null. */
  notice: Message | null
  /** `404`: the row is gone — close the dialog, reload the list, toast. */
  closeDialog: boolean
  reload: boolean
  /** `503` / `429`: start the §18 wait ("wait N s", submit disabled). */
  unavailable: boolean
}

interface FieldError {
  field?: unknown
  message?: unknown
}

/** "Try again" only for a problem with `retryable: true` (CLAUDE.md §7.1; network errors are retryable). */
export const canRetry = (error: unknown): boolean => isProblemError(error) && error.retryable

const none: StaffProblem = {
  fields: {},
  notice: null,
  closeDialog: false,
  reload: false,
  unavailable: false,
}

/**
 * Maps a problem to the dialog. `formFields` = the request field names the dialog shows; a
 * server field error for anything else becomes the dialog notice.
 */
export function describeStaffProblem(error: unknown, formFields: readonly string[]): StaffProblem {
  if (!isProblemError(error)) return { ...none, notice: { key: 'admin.common.errors.generic' } }
  if (error.status === 0) return { ...none, notice: { key: 'admin.common.errors.network' } }
  if (error.status === 503 || error.status === 429) {
    return {
      ...none,
      unavailable: true,
      notice: { key: 'admin.common.errors.unavailable' },
    }
  }
  if (error.status === 404)
    return {
      ...none,
      closeDialog: true,
      reload: true,
      notice: { key: 'admin.common.errors.gone' },
    }
  if (error.code === 'PHONE_ALREADY_REGISTERED') {
    return {
      ...none,
      fields: { phone_number: { key: 'admin.staff.errors.phoneUsed' } },
    }
  }

  const fields: Record<string, Message> = {}
  const others: string[] = []
  const list = Array.isArray(error.extras.errors) ? (error.extras.errors as FieldError[]) : []
  for (const item of list) {
    const field = typeof item.field === 'string' ? item.field : ''
    const text = typeof item.message === 'string' ? item.message : (error.detail ?? error.title)
    if (formFields.includes(field) && !fields[field]) fields[field] = { text }
    else others.push(text)
  }
  if (list.length > 0)
    return {
      ...none,
      fields,
      notice: others.length > 0 ? { text: others.join(' ') } : null,
    }
  return { ...none, notice: { text: error.detail ?? error.title } }
}
