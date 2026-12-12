import { isProblemError } from '@/shared/api/problem'

/** A message: an i18n key, or the server's plain-language text. */
export type Message = { key: string } | { text: string }

/** What a failed crew / member write means for the dialog or panel (R1, R2). */
export interface CrewProblem {
  fields: Record<string, Message>
  notice: Message | null
  /** `404`: the row is gone — close, reload, toast. */
  closeDialog: boolean
  reload: boolean
  /** `503` / `429`: the §18 wait ("Wait N s", submit disabled). */
  unavailable: boolean
}

interface FieldError {
  field?: unknown
  message?: unknown
}

/** "Try again" only for `retryable: true` (CLAUDE.md §7.1). */
export const canRetry = (error: unknown): boolean => isProblemError(error) && error.retryable

const none: CrewProblem = {
  fields: {},
  notice: null,
  closeDialog: false,
  reload: false,
  unavailable: false,
}

/** `formFields` = request field names the dialog shows; other field errors become the notice. */
export function describeCrewProblem(error: unknown, formFields: readonly string[]): CrewProblem {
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
  if (error.code === 'CREW_INACTIVE')
    return {
      ...none,
      reload: true,
      notice: { key: 'admin.crews.errors.inactive' },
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
