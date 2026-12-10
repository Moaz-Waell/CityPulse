import { isProblemError } from '@/shared/api/problem'

/** What a failed decision means for the manager (P5-05 R6, R8). */
export interface DecisionProblem {
  /** i18n key, or null when `text` (the server's plain-language detail/title) is shown. */
  key: string | null
  text?: string
  /** The dispute or ticket moved under us: reload the list (+ badge), close the dialog, toast. */
  reload: boolean
  /** `503`: start the §18 wait. */
  unavailable: boolean
}

const base: DecisionProblem = { key: null, reload: false, unavailable: false }

export function describeDecisionProblem(error: unknown): DecisionProblem {
  if (!isProblemError(error)) return { ...base, key: 'disputes.problems.generic' }
  if (error.status === 503) return { ...base, key: 'disputes.problems.unavailable', unavailable: true }
  if (error.status === 0) return { ...base, key: 'disputes.problems.network' }
  switch (error.code) {
    case 'DISPUTE_ALREADY_DECIDED':
    case 'TICKET_INVALID_TRANSITION':
    case 'NOT_FOUND':
      return { ...base, key: `disputes.problems.${error.code}`, reload: true }
  }
  return { ...base, text: error.detail ?? error.title, reload: error.status === 409 }
}
