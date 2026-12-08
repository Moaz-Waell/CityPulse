import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton } from '@/shared/design-system'
import type { AlertView, LifecycleAction, LifecycleBody } from '../api/emergencyApi'
import { useLifecycle } from '../api/queries'
import { actionsFor, describeProblem, type ProblemMeaning } from '../model/actions'
import { useCountdown } from '../model/useCountdown'
import { ClassifyDialog } from './ClassifyDialog'
import { FalseAlarmDialog } from './FalseAlarmDialog'

export interface ActionBarProps {
  view: AlertView
  userId: string | null
  /** Apply a lifecycle `200` to the live store. */
  onView: (view: AlertView) => void
  /** Re-read the alert after a 409 / 403. */
  onReload: (id: string) => Promise<void>
}

const VARIANT: Record<LifecycleAction, 'primary' | 'secondary' | 'danger'> = {
  acknowledge: 'primary',
  dispatch: 'primary',
  'on-scene': 'primary',
  close: 'primary',
  'false-alarm': 'danger',
}

/**
 * Lifecycle buttons by status and handler (R5, §19.5). `409` reloads the alert and explains it;
 * `403 NOT_HANDLER` reloads (the buttons then show disabled with the reason); `503` keeps the
 * buttons disabled while "wait N s" counts down (§18). Never shows a phone number.
 */
export function ActionBar({ view, userId, onView, onReload }: ActionBarProps) {
  const { t } = useTranslation()
  const mutation = useLifecycle(view.id, onView)
  const [dialog, setDialog] = useState<'classify' | 'false-alarm' | null>(null)
  const [meaning, setMeaning] = useState<ProblemMeaning | null>(null)
  const attempts = useRef(0)
  const countdown = useCountdown()
  const buttons = actionsFor(view, userId)
  const waiting = countdown.remaining > 0

  const run = (action: LifecycleAction, body?: LifecycleBody) => {
    setMeaning(null)
    mutation.mutate(
      { action, body },
      {
        onSuccess: () => {
          attempts.current = 0
          setDialog(null)
        },
        onError: (error) => {
          const m = describeProblem(error, attempts.current)
          if (m.waitS > 0) {
            attempts.current += 1
            countdown.start(m.waitS)
          }
          setMeaning(m)
          setDialog(null)
          if (m.reload) void onReload(view.id)
        },
      },
    )
  }

  const press = (action: LifecycleAction) => {
    if (action === 'acknowledge') setDialog('classify')
    else if (action === 'false-alarm') setDialog('false-alarm')
    else run(action)
  }

  const disabledHint = buttons.some((b) => !b.enabled)
  const message = meaning
    ? meaning.key
      ? t(meaning.key, { ...meaning.params, seconds: countdown.remaining || meaning.waitS })
      : meaning.text
    : null
  // A final alert has no buttons, but a problem (e.g. 409 ALERT_FINAL) must still be explained.
  if (buttons.length === 0 && !message) return null

  return (
    <div className="flex flex-col gap-2" data-testid="action-bar">
      <div className="flex flex-wrap gap-2">
        {buttons.map((b) => (
          <CpButton
            key={b.action}
            size="dense"
            variant={VARIANT[b.action]}
            disabled={!b.enabled || waiting || mutation.isPending}
            loading={mutation.isPending && mutation.variables?.action === b.action}
            title={b.reasonKey ? t(b.reasonKey) : undefined}
            aria-describedby={b.reasonKey ? 'action-hint' : undefined}
            data-testid={`action-${b.action}`}
            onClick={() => press(b.action)}
          >
            {waiting ? t('dispatcher.actions.waiting', { seconds: countdown.remaining }) : t(`dispatcher.actions.${b.action}`)}
          </CpButton>
        ))}
      </div>
      {disabledHint ? (
        <p id="action-hint" className="text-caption text-text-muted" data-testid="action-hint">
          {t('dispatcher.actions.notHandlerHint')}
        </p>
      ) : null}
      {message ? (
        <p role="alert" className="text-caption text-danger" data-testid="action-problem">
          {message}
        </p>
      ) : null}
      {dialog === 'classify' ? (
        <ClassifyDialog
          view={view}
          open
          onOpenChange={(open) => !open && setDialog(null)}
          pending={mutation.isPending}
          onSubmit={(body) => run('acknowledge', body)}
        />
      ) : null}
      {dialog === 'false-alarm' ? (
        <FalseAlarmDialog
          open
          onOpenChange={(open) => !open && setDialog(null)}
          pending={mutation.isPending}
          onSubmit={(reason) => run('false-alarm', { reason })}
        />
      ) : null}
    </div>
  )
}
