import { Siren } from '@phosphor-icons/react'
import { type KeyboardEvent, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useStore } from 'zustand'
import { CpBranchTag, CpEmptyState, CpStatusBadge, type BranchKey, type EmergencyStatusKey } from '@/shared/design-system'
import { subTypeKey } from '../model/labels'
import { queueOf, recentOf } from '../model/store'
import type { EmergencyLive } from '../model/useEmergencyLive'
import { useNow } from '../model/useNow'
import { AlertQueueRow } from './AlertQueueRow'

export interface AlertQueueProps {
  live: EmergencyLive
  selectedId: string | null
  /** Highlight (keyboard ↑/↓) without opening. */
  onSelect: (id: string) => void
  /** Click or Enter: open the drawer. */
  onOpen: (id: string) => void
}

/**
 * Alert rail (R3): live queue (RECEIVED first, P1 → P3, oldest first) and a "Recent" list of
 * finished alerts (kept until reload). Keyboard: ↑/↓ move the selection, Enter opens it.
 */
export function AlertQueue({ live, selectedId, onSelect, onOpen }: AlertQueueProps) {
  const { t } = useTranslation()
  const alerts = useStore(live.store, (s) => s.alerts)
  const now = useNow()
  const queue = useMemo(() => queueOf(alerts, now), [alerts, now])
  const recent = useMemo(() => recentOf(alerts), [alerts])
  const [showRecent, setShowRecent] = useState(false)

  const onKeyDown = (e: KeyboardEvent<HTMLUListElement>) => {
    if (queue.length === 0) return
    const index = queue.findIndex((a) => a.view.id === selectedId)
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const next =
        e.key === 'ArrowDown' ? Math.min(queue.length - 1, index + 1) : Math.max(0, index === -1 ? 0 : index - 1)
      const id = queue[next]!.view.id
      onSelect(id)
      document.getElementById(`alert-row-${id}`)?.scrollIntoView?.({ block: 'nearest' })
    } else if (e.key === 'Enter' && selectedId) {
      e.preventDefault()
      onOpen(selectedId)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {queue.length === 0 ? (
        <CpEmptyState icon={Siren} title={t('pages.dispatcher.emptyTitle')} help={t('pages.dispatcher.emptyHelp')} />
      ) : (
        <ul
          role="listbox"
          tabIndex={0}
          aria-label={t('dispatcher.queue.label')}
          aria-activedescendant={selectedId ? `alert-row-${selectedId}` : undefined}
          aria-describedby="alert-queue-hint"
          onKeyDown={onKeyDown}
          data-testid="alert-queue"
          className="min-h-0 flex-1 overflow-y-auto outline-none focus-visible:focus-ring"
        >
          {queue.map((alert) => (
            <AlertQueueRow
              key={alert.view.id}
              alert={alert}
              now={now}
              selected={alert.view.id === selectedId}
              onOpen={onOpen}
              onFocusRow={onSelect}
            />
          ))}
        </ul>
      )}
      <p id="alert-queue-hint" className="sr-only">
        {t('dispatcher.queue.keyboardHint')}
      </p>
      <section
        className={showRecent ? 'flex min-h-0 flex-1 flex-col border-t border-border' : 'shrink-0 border-t border-border'}
        aria-label={t('dispatcher.queue.recent')}
      >
        <button
          type="button"
          className="flex h-8 w-full items-center justify-between px-3 text-label text-text-muted hover:bg-surface"
          aria-expanded={showRecent}
          onClick={() => setShowRecent((v) => !v)}
          data-testid="recent-toggle"
        >
          <span>{t('dispatcher.queue.recent')}</span>
          <span className="tnum">{recent.length}</span>
        </button>
        {showRecent ? (
          recent.length === 0 ? (
            <p className="px-3 pb-2 text-caption text-text-muted">{t('dispatcher.queue.recentEmpty')}</p>
          ) : (
            <ul className="min-h-0 flex-1 overflow-y-auto" data-testid="recent-list">
              {recent.map(({ view }) => (
                <li key={view.id}>
                  <button
                    type="button"
                    onClick={() => onOpen(view.id)}
                    data-testid="recent-row"
                    data-alert-id={view.id}
                    className="flex h-8 w-full items-center gap-2 px-3 text-start text-label hover:bg-surface"
                  >
                    <CpBranchTag branch={view.branch as BranchKey} />
                    <span className="min-w-0 flex-1 truncate">{t(subTypeKey(view.sub_type))}</span>
                    <CpStatusBadge kind="emergency" status={view.status as EmergencyStatusKey} />
                  </button>
                </li>
              ))}
            </ul>
          )
        ) : null}
      </section>
    </div>
  )
}
