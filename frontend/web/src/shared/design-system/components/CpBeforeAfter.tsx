import { ImageBroken } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { formatDateTime } from '@/shared/lib/format'
import { cssVar, TICKET_STATUS_STYLES } from '../statusVocabulary'
import { CpDialog } from './CpDialog'
import { cn } from './cn'

export interface CpBeforeAfterPhoto {
  id: string
  /** Presigned GET (15 min). Only ever used as `src` — never shown, logged or put in a label. */
  url: string
  /** Capture time, else upload time (UTC ISO). The API gives no capture position, so no distance. */
  time?: string | null
}

export interface CpBeforeAfterPane {
  key: string
  label: string
  photos: readonly CpBeforeAfterPhoto[]
  /** The citizen's dispute photo: orange `DISPUTED_ESCALATED` frame. */
  disputed?: boolean
}

export interface CpBeforeAfterProps {
  /** 2 panes (before / after) or 3 (+ the citizen's photo on the disputes review). */
  panes: readonly CpBeforeAfterPane[]
  /** "Photo not available". */
  missing: string
  alt: (paneLabel: string, n: number) => string
  open: (paneLabel: string, n: number) => string
  /**
   * Called once, on the first image that fails (presigned URLs expire after 15 min). Return true
   * when the caller started a refetch for fresh URLs (the image waits for them), false when it
   * will not (e.g. a list that already refetched once): the photo shows `missing` at once. Any
   * later failure shows `missing` instead of a broken image.
   */
  onImageError?: () => boolean
  className?: string
}

/** Side-by-side photos (DESIGN_SYSTEM §6 `CpBeforeAfter`, web variant with 2 or 3 panes). */
export function CpBeforeAfter({ panes, missing, alt, open, onImageError, className }: CpBeforeAfterProps) {
  const { i18n } = useTranslation()
  const refetched = useRef(false)
  // Keyed by URL: the fresh URLs from a refetch get a new try automatically.
  const [failed, setFailed] = useState<ReadonlySet<string>>(new Set())
  const [viewing, setViewing] = useState<{ pane: CpBeforeAfterPane; index: number } | null>(null)

  const handleError = (photo: CpBeforeAfterPhoto) => {
    if (onImageError && !refetched.current) {
      refetched.current = true
      if (onImageError()) return
    }
    setFailed((s) => new Set(s).add(photo.url))
  }

  const disputedColor = cssVar(TICKET_STATUS_STYLES.DISPUTED_ESCALATED.fg)
  const current = viewing ? viewing.pane.photos[viewing.index] : undefined

  const missingTile = (large: boolean) => (
    <div
      className={cn(
        'flex flex-col items-center justify-center gap-1 rounded-sm bg-surface-sunken p-2 text-center text-caption text-text-muted',
        large ? 'aspect-4/3' : 'aspect-square',
      )}
    >
      <ImageBroken size={large ? 32 : 16} aria-hidden />
      {large ? <span>{missing}</span> : <span className="sr-only">{missing}</span>}
    </div>
  )

  const tile = (pane: CpBeforeAfterPane, photo: CpBeforeAfterPhoto, index: number, large: boolean) =>
    failed.has(photo.url) ? (
      missingTile(large)
    ) : (
      <button
        type="button"
        onClick={() => setViewing({ pane, index })}
        aria-label={open(pane.label, index + 1)}
        className="block w-full overflow-hidden rounded-sm border border-border focus-visible:focus-ring"
      >
        <img
          src={photo.url}
          alt={alt(pane.label, index + 1)}
          loading="lazy"
          onError={() => handleError(photo)}
          className={cn('w-full object-cover', large ? 'aspect-4/3' : 'aspect-square')}
        />
      </button>
    )

  return (
    <div
      data-testid="cp-before-after"
      data-panes={panes.length}
      className={cn('grid gap-3', panes.length === 3 ? 'grid-cols-3' : 'grid-cols-2', className)}
    >
      {panes.map((pane) => {
        const [first, ...rest] = pane.photos
        return (
          <figure
            key={pane.key}
            data-testid={`cp-before-after-pane-${pane.key}`}
            data-disputed={pane.disputed ? 'true' : undefined}
            className={cn('flex min-w-0 flex-col gap-2 rounded-md border p-2', pane.disputed ? 'border-2' : 'border-border')}
            style={pane.disputed ? { borderColor: disputedColor } : undefined}
          >
            <figcaption className="flex items-baseline justify-between gap-2">
              <span className="text-label text-text">{pane.label}</span>
              {first?.time ? (
                <time dateTime={first.time} className="text-caption text-text-muted tnum">
                  {formatDateTime(first.time, i18n.language)}
                </time>
              ) : null}
            </figcaption>
            {first ? tile(pane, first, 0, true) : missingTile(true)}
            {rest.length > 0 ? (
              <ul className="grid grid-cols-4 gap-1">
                {rest.map((photo, i) => (
                  <li key={photo.id}>{tile(pane, photo, i + 1, false)}</li>
                ))}
              </ul>
            ) : null}
          </figure>
        )
      })}
      <CpDialog
        open={current !== undefined}
        onOpenChange={(o) => {
          if (!o) setViewing(null)
        }}
        title={viewing ? viewing.pane.label : ''}
        className="max-w-console"
      >
        {current && viewing ? (
          failed.has(current.url) ? (
            missingTile(true)
          ) : (
            <img
              src={current.url}
              alt={alt(viewing.pane.label, viewing.index + 1)}
              onError={() => handleError(current)}
              className="max-h-screen w-full rounded-sm object-contain"
            />
          )
        ) : null}
      </CpDialog>
    </div>
  )
}
