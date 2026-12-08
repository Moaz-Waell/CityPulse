import { useTranslation } from 'react-i18next'
import { BRANCH_STYLES, type BranchKey, cssVar } from '../statusVocabulary'
import { cn } from './cn'

/** Solid branch colour + white text + branch glyph (DESIGN_SYSTEM §3.2). */
export function CpBranchTag({ branch, className }: { branch: BranchKey; className?: string }) {
  const { t } = useTranslation()
  const style = BRANCH_STYLES[branch]
  const IconCmp = style.icon
  return (
    <span
      data-branch={branch}
      className={cn('inline-flex items-center gap-1 rounded-xs px-2 py-0.5 text-label whitespace-nowrap', className)}
      style={{ color: cssVar(style.fg), backgroundColor: cssVar(style.bg) }}
    >
      <IconCmp size={14} weight="fill" aria-hidden className="shrink-0" />
      {/* Ellipsis only when a parent gives the tag less room than its label (dense queue row). */}
      <span className="min-w-0 truncate">{t(style.labelKey)}</span>
    </span>
  )
}
