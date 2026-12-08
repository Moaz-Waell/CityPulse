import { WifiSlash } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import type { ConnectionState } from '@/shared/realtime/consoleSocket'

/** Shows the live-feed state when it is not open (reconnecting after 1013/1006, stopped after 4403). */
export function ConnectionBanner({ state }: { state: ConnectionState }) {
  const { t } = useTranslation()
  if (state === 'open' || state === 'idle') return null
  const key =
    state === 'closed'
      ? 'dispatcher.connection.closed'
      : state === 'connecting'
        ? 'dispatcher.connection.connecting'
        : 'dispatcher.connection.reconnecting'
  return (
    <p
      role="status"
      data-testid="connection-banner"
      data-state={state}
      className="flex items-center gap-2 border-b border-border bg-surface px-3 py-1 text-caption text-warning"
    >
      <WifiSlash size={14} aria-hidden />
      {t(key)}
    </p>
  )
}
