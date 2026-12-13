import { useCallback, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog, toast } from '@/shared/design-system'
import type { Department } from '../api/adminConfigApi'
import { useConfigInvalidation, useDepartmentMutations } from '../api/queries'
import { departmentPatch } from '../model/patch'
import { validateCode, validateName } from '../model/validators'
import { Notice, ReadOnlyField, TextField } from './FormBits'
import { useConfigProblem } from './useConfigProblem'

const FIELDS = ['code', 'name'] as const

export interface DepartmentDialogProps {
  /** null = create. */
  department: Department | null
  onClose: () => void
}

/** R2: create (code + name) or edit (name only; the code is read-only text). */
export function DepartmentDialog({ department, onClose }: DepartmentDialogProps) {
  const { t } = useTranslation()
  const formId = useId()
  const editing = department !== null
  const [code, setCode] = useState('')
  const [name, setName] = useState(department?.name ?? '')
  const [submitted, setSubmitted] = useState(false)
  const { create, update } = useDepartmentMutations()
  const reload = useConfigInvalidation().departments
  const close = useCallback(() => onClose(), [onClose])
  const problem = useConfigProblem(FIELDS, close, reload)
  const pending = create.isPending || update.isPending

  // The code is checked as you type (once something is typed); the name on submit.
  const codeError = editing || (!code && !submitted) ? null : validateCode(code)
  const nameError = submitted ? validateName(name) : null
  const patch = editing ? departmentPatch(department, { name }) : null
  const unchanged = editing && patch === null

  const submit = () => {
    setSubmitted(true)
    if ((!editing && validateCode(code)) || validateName(name)) return
    problem.clear()
    const done = (title: string) => {
      problem.onSuccess()
      onClose()
      toast({ tone: 'success', title })
    }
    if (editing) {
      if (!patch) return
      update.mutate({ id: department.id, body: patch }, { onSuccess: () => done(t('admin.common.saved')), onError: problem.onError })
    } else {
      const body = { code: code.trim(), name: name.trim() }
      create.mutate(body, { onSuccess: () => done(t('admin.departments.added', { name: body.name })), onError: problem.onError })
    }
  }

  return (
    <CpDialog
      open
      onOpenChange={(o) => (o ? undefined : onClose())}
      title={editing ? t('admin.departments.editTitle', { name: department.name }) : t('admin.departments.createTitle')}
      footer={
        <>
          <CpButton variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            type="submit"
            form={formId}
            data-testid="department-submit"
            loading={pending}
            disabled={problem.waitSeconds > 0 || unchanged}
          >
            {problem.waitSeconds > 0
              ? t('admin.common.wait', { seconds: problem.waitSeconds })
              : t(editing ? 'admin.common.save' : 'admin.common.create')}
          </CpButton>
        </>
      }
    >
      <form
        id={formId}
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        {editing ? (
          <ReadOnlyField label={t('admin.common.codeReadOnly')}>{department.code}</ReadOnlyField>
        ) : (
          <TextField
            id={`${formId}-code`}
            label={t('admin.common.code')}
            hint={t('admin.common.codeHint')}
            mono
            autoComplete="off"
            spellCheck={false}
            value={code}
            onChange={(e) => {
              setCode(e.target.value.toUpperCase())
              problem.clearField('code')
            }}
            error={codeError ? { key: codeError } : problem.field('code')}
          />
        )}
        <TextField
          id={`${formId}-name`}
          label={t('admin.common.name')}
          maxLength={120}
          value={name}
          onChange={(e) => {
            setName(e.target.value)
            problem.clearField('name')
          }}
          error={nameError ? { key: nameError } : problem.field('name')}
        />
        <Notice message={problem.notice} />
      </form>
    </CpDialog>
  )
}
