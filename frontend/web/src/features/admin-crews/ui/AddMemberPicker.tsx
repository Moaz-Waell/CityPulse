import { MagnifyingGlass, UserPlus } from '@phosphor-icons/react'
import { useId, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, cn } from '@/shared/design-system'
import { filterWorkers, PICKER_VISIBLE, type WorkerOption } from '../model/workers'
import { INPUT_CLASS } from './FormBits'

export interface AddMemberPickerProps {
  options: readonly WorkerOption[]
  pending: boolean
  waitSeconds: number
  /** `reset` clears the picker; call it after a successful add (a failure keeps the choice). */
  onAdd: (worker: WorkerOption, isLead: boolean, reset: () => void) => void
}

/**
 * R2/R7 "Add worker": a combobox (type to search, ↑/↓ to move, Enter to pick, Esc to clear) over
 * active WORKER staff not yet in the crew. Shows names only, never phone numbers (R4).
 */
export function AddMemberPicker({ options, pending, waitSeconds, onAdd }: AddMemberPickerProps) {
  const { t } = useTranslation()
  const id = useId()
  const listId = `${id}-list`
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [picked, setPicked] = useState<WorkerOption | null>(null)
  const [isLead, setIsLead] = useState(false)

  const matches = useMemo(() => filterWorkers(options, query), [options, query])
  const visible = matches.slice(0, PICKER_VISIBLE)
  const hidden = matches.length - visible.length
  const expanded = open && picked === null
  const optionId = (i: number) => `${id}-opt-${i}`

  const choose = (w: WorkerOption) => {
    setPicked(w)
    setQuery(w.fullName)
    setOpen(false)
  }

  return (
    <div className="flex flex-col gap-3 rounded-md border border-border p-3">
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-search`} className="text-label text-text">
          {t('admin.crews.members.search')}
        </label>
        <div className="relative">
          <MagnifyingGlass size={16} aria-hidden className="pointer-events-none absolute start-3 top-3 text-text-muted" />
          <input
            id={`${id}-search`}
            role="combobox"
            aria-expanded={expanded}
            aria-controls={listId}
            aria-autocomplete="list"
            aria-activedescendant={expanded && visible[active] ? optionId(active) : undefined}
            aria-describedby={`${id}-hint`}
            autoComplete="off"
            className={cn(INPUT_CLASS, 'ps-10')}
            value={query}
            onFocus={() => setOpen(true)}
            onChange={(e) => {
              setQuery(e.target.value)
              setPicked(null)
              setActive(0)
              setOpen(true)
            }}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') {
                e.preventDefault()
                setOpen(true)
                setActive((a) => Math.min(a + 1, Math.max(0, visible.length - 1)))
              } else if (e.key === 'ArrowUp') {
                e.preventDefault()
                setActive((a) => Math.max(0, a - 1))
              } else if (e.key === 'Enter' && expanded && visible[active]) {
                e.preventDefault()
                choose(visible[active])
              } else if (e.key === 'Escape' && expanded) {
                e.preventDefault()
                setOpen(false)
              }
            }}
          />
        </div>
        <p id={`${id}-hint`} className="text-caption text-text-muted">
          {t('admin.crews.members.searchHint')}
        </p>
      </div>
      {expanded ? (
        <ul
          id={listId}
          role="listbox"
          aria-label={t('admin.crews.members.search')}
          className="flex flex-col rounded-sm border border-border"
        >
          {visible.length === 0 ? (
            <li role="presentation" className="px-3 py-2 text-body text-text-muted">
              {t('admin.crews.members.noMatches')}
            </li>
          ) : (
            visible.map((w, i) => (
              <li
                key={w.userId}
                id={optionId(i)}
                role="option"
                aria-selected={i === active}
                className={cn(
                  'cursor-pointer px-3 py-2 text-body',
                  i === active ? 'bg-primary-subtle' : 'hover:bg-surface-sunken',
                )}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(w)}
                // Focus stays in the combobox (aria-activedescendant); this covers assistive tech that clicks via keys.
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') choose(w)
                }}
              >
                {w.fullName}
              </li>
            ))
          )}
          {hidden > 0 ? (
            <li role="presentation" className="px-3 py-2 text-caption text-text-muted">
              {t('admin.crews.members.moreMatches', { count: hidden })}
            </li>
          ) : null}
        </ul>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-body text-text">
          <input type="checkbox" checked={isLead} onChange={(e) => setIsLead(e.target.checked)} />
          {t('admin.crews.members.addAsLead')}
        </label>
        <CpButton
          icon={UserPlus}
          loading={pending}
          disabled={picked === null || waitSeconds > 0}
          onClick={() => {
            if (!picked) return
            onAdd(picked, isLead, () => {
              setPicked(null)
              setQuery('')
              setIsLead(false)
            })
          }}
        >
          {waitSeconds > 0 ? t('admin.common.wait', { seconds: waitSeconds }) : t('admin.crews.members.add')}
        </CpButton>
      </div>
    </div>
  )
}
