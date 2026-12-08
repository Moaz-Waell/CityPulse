import { ClockCounterClockwise } from '@phosphor-icons/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  AlertDrawer,
  AlertMap,
  AlertQueue,
  ConnectionBanner,
  HistoryDrawer,
  SoundToggle,
  useEmergencyLive,
  type EmergencyLiveOptions,
} from '@/features/emergency-live'
import { CpButton } from '@/shared/design-system'

/**
 * Dispatcher live console (dark by default, P4-04): 320 px alert rail + live map, alert drawer
 * with lifecycle actions and the FR-13 call, and the History drawer.
 */
export function DispatcherConsolePage({ liveOptions }: { liveOptions?: EmergencyLiveOptions } = {}) {
  const { t } = useTranslation()
  const live = useEmergencyLive(liveOptions)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [openId, setOpenId] = useState<string | null>(null)
  const [follow, setFollow] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [historyAlertId, setHistoryAlertId] = useState<string | null>(null)

  const open = (id: string) => {
    setSelectedId(id)
    setOpenId(id)
  }

  return (
    <div className="flex min-h-0 min-w-console flex-1">
      <aside
        aria-label={t('pages.dispatcher.queueTitle')}
        className="flex w-rail shrink-0 flex-col border-e border-border bg-surface-sunken"
        data-testid="dispatcher-rail"
      >
        <div className="flex h-12 shrink-0 items-center justify-between gap-2 px-3">
          <h1 className="text-h3 text-text">{t('pages.dispatcher.queueTitle')}</h1>
          <div className="flex items-center gap-1">
            <SoundToggle live={live} />
            <CpButton
              size="dense"
              variant="ghost"
              icon={ClockCounterClockwise}
              onClick={() => setHistoryOpen(true)}
              data-testid="history-open"
            >
              {t('dispatcher.history.open')}
            </CpButton>
          </div>
        </div>
        <ConnectionBanner state={live.connection} />
        <AlertQueue live={live} selectedId={selectedId} onSelect={setSelectedId} onOpen={open} />
      </aside>
      <section className="min-h-0 flex-1" aria-label={t('pages.dispatcher.title')}>
        <AlertMap live={live} selectedId={selectedId} onOpen={open} follow={follow} onFollowChange={setFollow} />
      </section>
      <AlertDrawer alertId={openId} onClose={() => setOpenId(null)} live={live} userId={live.userId} />
      <HistoryDrawer open={historyOpen} onOpenChange={setHistoryOpen} onOpenAlert={setHistoryAlertId} />
      <AlertDrawer alertId={historyAlertId} onClose={() => setHistoryAlertId(null)} userId={live.userId} />
    </div>
  )
}
