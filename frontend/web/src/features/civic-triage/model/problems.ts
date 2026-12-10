import { isProblemError } from '@/shared/api/problem'

/** What a failed triage / reject / assign means for the manager (P5-05 R3, R8). */
export interface TriageProblem {
  /** i18n key, or null when `text` (the server's plain-language detail/title) is shown. */
  key: string | null
  text?: string
  /** Reload the ticket and the queues (the state moved under us). */
  reload: boolean
  /** Reload the crew list (a crew went inactive). */
  reloadCrews: boolean
  /** The action no longer applies: close the dialog and tell the manager with a toast. */
  closeDialog: boolean
  /** `503`: start the §18 wait (submit disabled while "wait N s" shows). */
  unavailable: boolean
}

const base: TriageProblem = { key: null, reload: false, reloadCrews: false, closeDialog: false, unavailable: false }

export function describeTriageProblem(error: unknown): TriageProblem {
  if (!isProblemError(error)) return { ...base, key: 'triage.problems.generic' }
  if (error.status === 503) return { ...base, key: 'triage.problems.unavailable', unavailable: true }
  if (error.status === 0) return { ...base, key: 'triage.problems.network' }
  switch (error.code) {
    case 'ACTIVE_WORK_ORDER_EXISTS':
      return { ...base, key: 'triage.problems.ACTIVE_WORK_ORDER_EXISTS', reload: true }
    case 'CREW_INACTIVE':
      return { ...base, key: 'triage.problems.CREW_INACTIVE', reloadCrews: true }
    case 'TICKET_INVALID_TRANSITION':
      return { ...base, key: 'triage.problems.TICKET_INVALID_TRANSITION', reload: true, closeDialog: true }
    case 'TICKET_NOT_FOUND':
      return { ...base, key: 'triage.problems.TICKET_NOT_FOUND', reload: true, closeDialog: true }
  }
  return { ...base, text: error.detail ?? error.title, reload: error.status === 409 }
}
