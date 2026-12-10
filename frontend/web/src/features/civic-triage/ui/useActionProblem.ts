import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { queryKeys } from '@/shared/api/queryKeys'
import { useRetryCountdown } from '@/shared/api/retryWait'
import { toast } from '@/shared/design-system'
import { refreshTicket } from '../api/queries'
import { describeTriageProblem, type TriageProblem } from '../model/problems'

/**
 * Error handling shared by the three dialogs (R3, R8): reload when the state moved, close the
 * dialog with a toast when the action no longer applies, keep the problem inline otherwise, and
 * run the §18 wait on a `503` (submit disabled while "wait N s" shows).
 */
export function useActionProblem(ticketId: string, close: () => void) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { seconds: waitSeconds, start: startWait, reset: resetWait } = useRetryCountdown()
  const [problem, setProblem] = useState<TriageProblem | null>(null)

  const onError = useCallback(
    (error: unknown) => {
      const meaning = describeTriageProblem(error)
      if (meaning.unavailable) startWait(error)
      if (meaning.reload) void refreshTicket(queryClient, ticketId)
      if (meaning.reloadCrews) void queryClient.invalidateQueries({ queryKey: queryKeys.civic.crews() })
      if (meaning.closeDialog) {
        setProblem(null)
        close()
        toast({ tone: 'warning', title: meaning.key ? t(meaning.key) : (meaning.text ?? '') })
        return
      }
      setProblem(meaning)
    },
    [close, queryClient, startWait, t, ticketId],
  )

  const onSuccess = useCallback(() => {
    setProblem(null)
    resetWait()
  }, [resetWait])

  return { problem, waitSeconds, onError, onSuccess, clear: () => setProblem(null) }
}
