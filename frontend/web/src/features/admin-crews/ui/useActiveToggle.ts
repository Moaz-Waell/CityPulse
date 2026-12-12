import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from '@/shared/design-system'
import { describeCrewProblem } from '../model/problems'
import { messageText } from './messages'
import { useCrewProblem } from './useCrewProblem'

interface Row {
  id: number
  name: string
  is_active: boolean
}

/**
 * Active switch (R2–R4): deactivating asks first (confirm dialog); reactivating does not.
 * `update` sends `PATCH {is_active}` only.
 */
export function useActiveToggle<T extends Row>(update: (row: T, isActive: boolean) => Promise<unknown>, reload: () => unknown) {
  const { t } = useTranslation()
  const [confirming, setConfirming] = useState<T | null>(null)
  const [pendingId, setPendingId] = useState<number | null>(null)
  const close = useCallback(() => setConfirming(null), [])
  const problem = useCrewProblem([], close, reload)

  const run = async (row: T, isActive: boolean) => {
    setPendingId(row.id)
    try {
      await update(row, isActive)
      problem.onSuccess()
      setConfirming(null)
      toast({
        tone: 'success',
        title: t(isActive ? 'admin.common.activated' : 'admin.common.deactivated', { name: row.name }),
      })
    } catch (error) {
      if (isActive) {
        // No dialog for reactivation: the toast carries the problem.
        const meaning = describeCrewProblem(error, [])
        if (meaning.reload) void reload()
        toast({
          tone: 'warning',
          title: meaning.notice ? messageText(t, meaning.notice) : t('admin.common.errors.generic'),
        })
      } else {
        problem.onError(error)
      }
    } finally {
      setPendingId(null)
    }
  }

  const toggle = (row: T) => {
    if (row.is_active) {
      problem.clear()
      setConfirming(row)
    } else void run(row, true)
  }

  return {
    toggle,
    confirming,
    pendingId,
    confirm: () => (confirming ? run(confirming, false) : undefined),
    cancel: close,
    notice: problem.notice,
    waitSeconds: problem.waitSeconds,
  }
}
