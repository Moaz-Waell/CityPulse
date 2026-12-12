import { useCallback, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog, toast } from '@/shared/design-system'
import type { Category, Department } from '../api/adminConfigApi'
import { useCategoryMutations, useConfigInvalidation } from '../api/queries'
import { categoryPatch } from '../model/patch'
import { validateCode, validateName, validateSlaHours, validateSortOrder } from '../model/validators'
import { FieldError, INPUT_CLASS, Notice, ReadOnlyField, TextField } from './FormBits'
import { useConfigProblem } from './useConfigProblem'

const FIELDS = ['code', 'name', 'department_id', 'sla_hours', 'sort_order'] as const

export interface CategoryDialogProps {
  /** null = create. */
  category: Category | null
  departments: readonly Department[]
  onClose: () => void
}

/**
 * R3: create (code, name, department, SLA hours, sort order) or edit (all but the code).
 * Inactive departments stay selectable, labelled "(inactive)" (§21.1 allows them).
 */
export function CategoryDialog({ category, departments, onClose }: CategoryDialogProps) {
  const { t } = useTranslation()
  const formId = useId()
  const editing = category !== null
  const firstActive = departments.find((d) => d.is_active) ?? departments[0]
  const [code, setCode] = useState('')
  const [name, setName] = useState(category?.name ?? '')
  const [departmentId, setDepartmentId] = useState<number | null>(category?.department_id ?? firstActive?.id ?? null)
  const [slaHours, setSlaHours] = useState(category ? String(category.sla_hours) : '')
  const [sortOrder, setSortOrder] = useState(category ? String(category.sort_order) : '')
  const [submitted, setSubmitted] = useState(false)
  const { create, update } = useCategoryMutations()
  const reload = useConfigInvalidation().categories
  const close = useCallback(() => onClose(), [onClose])
  const problem = useConfigProblem(FIELDS, close, reload)
  const pending = create.isPending || update.isPending

  const codeError = editing || (!code && !submitted) ? null : validateCode(code)
  const nameError = submitted ? validateName(name) : null
  const slaError = submitted || slaHours ? validateSlaHours(slaHours) : null
  const sortError = validateSortOrder(sortOrder)
  const noDepartments = departmentId === null
  const invalid =
    (!editing && validateCode(code) !== null) ||
    validateName(name) !== null ||
    validateSlaHours(slaHours) !== null ||
    sortError !== null ||
    noDepartments
  const patch =
    editing && departmentId !== null && !invalid ? categoryPatch(category, { name, departmentId, slaHours, sortOrder }) : null
  const unchanged = editing && !invalid && patch === null

  const submit = () => {
    setSubmitted(true)
    if (invalid || departmentId === null) return
    problem.clear()
    const done = (title: string) => {
      problem.onSuccess()
      onClose()
      toast({ tone: 'success', title })
    }
    if (editing) {
      if (!patch) return
      update.mutate({ id: category.id, body: patch }, { onSuccess: () => done(t('admin.common.saved')), onError: problem.onError })
      return
    }
    const sort = sortOrder.trim()
    create.mutate(
      {
        code: code.trim(),
        name: name.trim(),
        department_id: departmentId,
        sla_hours: Number(slaHours.trim()),
        ...(sort ? { sort_order: Number(sort) } : {}),
      },
      { onSuccess: () => done(t('admin.categories.added')), onError: problem.onError },
    )
  }

  const field = (key: string, local: string | null) => (local ? { key: local } : problem.field(key))
  const departmentError = noDepartments && submitted ? { key: 'admin.categories.noDepartments' } : problem.field('department_id')

  return (
    <CpDialog
      open
      onOpenChange={(o) => (o ? undefined : onClose())}
      title={editing ? t('admin.categories.editTitle', { name: category.name }) : t('admin.categories.createTitle')}
      footer={
        <>
          <CpButton variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            type="submit"
            form={formId}
            data-testid="category-submit"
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
          <ReadOnlyField label={t('admin.common.codeReadOnly')}>{category.code}</ReadOnlyField>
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
            error={field('code', codeError)}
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
          error={field('name', nameError)}
        />
        <div className="flex flex-col gap-1">
          <label htmlFor={`${formId}-department`} className="text-label text-text">
            {t('admin.categories.department')}
          </label>
          <select
            id={`${formId}-department`}
            className={INPUT_CLASS}
            value={departmentId ?? ''}
            disabled={departments.length === 0}
            aria-invalid={departmentError ? true : undefined}
            aria-describedby={departmentError ? `${formId}-department-error` : undefined}
            onChange={(e) => {
              setDepartmentId(Number(e.target.value))
              problem.clearField('department_id')
            }}
          >
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.is_active ? d.name : t('admin.categories.departmentInactive', { name: d.name })}
              </option>
            ))}
          </select>
          <FieldError id={`${formId}-department-error`} message={departmentError ?? null} />
        </div>
        <div className="grid grid-cols-2 gap-4">
          <TextField
            id={`${formId}-sla`}
            label={t('admin.categories.sla')}
            hint={t('admin.categories.slaHint')}
            inputMode="numeric"
            className="tnum"
            value={slaHours}
            onChange={(e) => {
              setSlaHours(e.target.value)
              problem.clearField('sla_hours')
            }}
            error={field('sla_hours', slaError)}
          />
          <TextField
            id={`${formId}-sort`}
            label={t('admin.categories.sortOrder')}
            hint={t('admin.categories.sortOrderHint')}
            inputMode="numeric"
            className="tnum"
            value={sortOrder}
            onChange={(e) => {
              setSortOrder(e.target.value)
              problem.clearField('sort_order')
            }}
            error={field('sort_order', sortError)}
          />
        </div>
        <Notice message={problem.notice} />
      </form>
    </CpDialog>
  )
}
