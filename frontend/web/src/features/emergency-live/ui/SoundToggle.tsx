import { SpeakerHigh, SpeakerSlash } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpButton } from '@/shared/design-system'
import type { EmergencyLive } from '../model/useEmergencyLive'

/** R6: mute toggle (stored in localStorage) + "Click to enable sound" until the browser allows audio. */
export function SoundToggle({ live }: { live: EmergencyLive }) {
  const { t } = useTranslation()
  const { muted, unlocked, setMuted, enable } = live.sound
  return (
    <div className="flex items-center gap-1">
      {!unlocked && !muted ? (
        <CpButton size="dense" variant="secondary" onClick={() => void enable()} data-testid="sound-enable">
          {t('dispatcher.sound.enable')}
        </CpButton>
      ) : null}
      <button
        type="button"
        aria-pressed={muted}
        aria-label={muted ? t('dispatcher.sound.unmute') : t('dispatcher.sound.mute')}
        title={muted ? t('dispatcher.sound.unmute') : t('dispatcher.sound.mute')}
        onClick={() => setMuted(!muted)}
        data-testid="sound-toggle"
        className="inline-flex h-8 w-8 items-center justify-center rounded-sm text-text-muted hover:bg-surface"
      >
        {muted ? <SpeakerSlash size={18} aria-hidden /> : <SpeakerHigh size={18} aria-hidden />}
      </button>
    </div>
  )
}
