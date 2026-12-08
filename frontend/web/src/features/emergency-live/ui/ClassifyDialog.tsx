import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  defaultPriority,
  EMERGENCY_BRANCHES,
  EMERGENCY_PRIORITIES,
  type EmergencyBranch,
  type EmergencyPriority,
  isSubTypeOf,
  subTypesFor,
} from '@/entities/emergency'
import { CpButton, CpDialog } from '@/shared/design-system'
import type { AcknowledgeBody, AlertView } from '../api/emergencyApi'
import { subTypeKey } from '../model/labels'

export interface ClassifyDialogProps {
  view: AlertView
  open: boolean
  onOpenChange: (open: boolean) => void
  onSubmit: (body: AcknowledgeBody) => void
  pending: boolean
}

const CLASSIFIED = EMERGENCY_BRANCHES.filter((b) => b !== 'UNCLASSIFIED')
const selectClass =
  'h-10 w-full rounded-sm border border-border-strong bg-surface px-3 text-body text-text focus-visible:focus-ring'

/**
 * Acknowledge + classify (R5, FR-06, §19.2/§19.5): branch is required for an UNCLASSIFIED alert,
 * sub-types are filtered by branch, priority defaults from §19.2 and stays editable.
 */
export function ClassifyDialog({ view, open, onOpenChange, onSubmit, pending }: ClassifyDialogProps) {
  const { t } = useTranslation()
  const unclassified = view.branch === 'UNCLASSIFIED'
  const [branch, setBranch] = useState<EmergencyBranch | ''>(unclassified ? '' : (view.branch as EmergencyBranch))
  const [subType, setSubType] = useState<string>(view.sub_type ?? '')
  const [priority, setPriority] = useState<EmergencyPriority>(view.priority as EmergencyPriority)
  const [priorityTouched, setPriorityTouched] = useState(false)
  const [showErrors, setShowErrors] = useState(false)

  const effectiveDefault = branch ? defaultPriority(branch, subType || null) : 'P1'
  const changeBranch = (next: EmergencyBranch | '') => {
    setBranch(next)
    const keep = next && isSubTypeOf(next, subType || null) ? subType : ''
    setSubType(keep)
    if (!priorityTouched && next) setPriority(defaultPriority(next, keep || null))
  }
  const changeSubType = (next: string) => {
    setSubType(next)
    if (!priorityTouched && branch) setPriority(defaultPriority(branch, next || null))
  }

  const branchMissing = branch === ''
  const submit = () => {
    if (branchMissing) {
      setShowErrors(true)
      return
    }
    onSubmit({ branch, sub_type: subType || null, priority })
  }

  // The dispatcher may change the branch on acknowledge, but never back to UNCLASSIFIED.
  const branchOptions = CLASSIFIED
  return (
    <CpDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('dispatcher.classify.title')}
      description={t('dispatcher.classify.description')}
      footer={
        <>
          <CpButton variant="secondary" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </CpButton>
          <CpButton onClick={submit} loading={pending} data-testid="classify-submit">
            {t('dispatcher.classify.submit')}
          </CpButton>
        </>
      }
    >
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
        noValidate
      >
        <div className="flex flex-col gap-1">
          <label htmlFor="classify-branch" className="text-label text-text">
            {t('dispatcher.classify.branch')}
          </label>
          <select
            id="classify-branch"
            className={selectClass}
            value={branch}
            required
            aria-invalid={showErrors && branchMissing}
            aria-describedby={showErrors && branchMissing ? 'classify-branch-error' : undefined}
            onChange={(e) => changeBranch(e.target.value as EmergencyBranch | '')}
          >
            {unclassified ? <option value="">{t('dispatcher.classify.branchPlaceholder')}</option> : null}
            {branchOptions.map((b) => (
              <option key={b} value={b}>
                {t(`branch.${b}`)}
              </option>
            ))}
          </select>
          {showErrors && branchMissing ? (
            <p id="classify-branch-error" role="alert" className="text-caption text-danger">
              {t('dispatcher.classify.branchRequired')}
            </p>
          ) : null}
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="classify-subtype" className="text-label text-text">
            {t('dispatcher.classify.subType')}
          </label>
          <select
            id="classify-subtype"
            className={selectClass}
            value={subType}
            disabled={!branch}
            onChange={(e) => changeSubType(e.target.value)}
          >
            <option value="">{t('dispatcher.classify.subTypeNone')}</option>
            {(branch ? subTypesFor(branch) : []).map((code) => (
              <option key={code} value={code}>
                {t(subTypeKey(code))}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor="classify-priority" className="text-label text-text">
            {t('dispatcher.classify.priority')}
          </label>
          <select
            id="classify-priority"
            className={selectClass}
            value={priority}
            onChange={(e) => {
              setPriorityTouched(true)
              setPriority(e.target.value as EmergencyPriority)
            }}
          >
            {EMERGENCY_PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {t(`priority.${p}`)}
              </option>
            ))}
          </select>
          <p className="text-caption text-text-muted">
            {t('dispatcher.classify.priorityDefault', { priority: effectiveDefault })}
          </p>
        </div>
      </form>
    </CpDialog>
  )
}
