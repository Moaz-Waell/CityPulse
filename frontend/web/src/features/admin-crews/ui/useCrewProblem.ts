import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRetryCountdown } from '@/shared/api/retryWait'
import { toast } from '@/shared/design-system'
import { type CrewProblem, describeCrewProblem, type Message } from '../model/problems'
import { messageText } from './messages'

/**
 * R1/R2 for one dialog or panel: field errors under their fields, a notice for the rest, `404` → close +
 * reload + toast, `503`/`429` → the §18 wait (submit disabled while "Wait N s" shows), offline →
 * the dialog stays open with the values.
 */
export function useCrewProblem(formFields: readonly string[], close: () => void, reload: () => unknown) {
  const { t } = useTranslation()
  const { seconds: waitSeconds, start: startWait, reset: resetWait } = useRetryCountdown()
  const [problem, setProblem] = useState<CrewProblem | null>(null)

  const onError = useCallback(
    (error: unknown) => {
      const meaning = describeCrewProblem(error, formFields)
      if (meaning.unavailable) startWait(error)
      if (meaning.reload) void reload()
      if (meaning.closeDialog) {
        setProblem(null)
        close()
        if (meaning.notice) toast({ tone: 'warning', title: messageText(t, meaning.notice) })
        return
      }
      setProblem(meaning)
    },
    [close, formFields, reload, startWait, t],
  )

  const onSuccess = useCallback(() => {
    setProblem(null)
    resetWait()
  }, [resetWait])

  /** A field's server message disappears once the user edits that field. */
  const clearField = useCallback((field: string) => {
    setProblem((p) => {
      if (!p?.fields[field]) return p
      const fields = { ...p.fields }
      delete fields[field]
      return { ...p, fields }
    })
  }, [])

  const field = (name: string): Message | undefined => problem?.fields[name]
  return {
    problem,
    notice: problem?.notice ?? null,
    field,
    waitSeconds,
    onError,
    onSuccess,
    clearField,
    clear: () => setProblem(null),
  }
}
