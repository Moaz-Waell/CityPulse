import { useCallback, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog, toast } from '@/shared/design-system'
import type { Crew, Department, Zone } from '../api/crewsApi'
import { useCrewMutations, useCrewsReload } from '../api/queries'
import { crewPatch } from '../model/patch'
import type { Message } from '../model/problems'
import { validateName, validateRequired } from '../model/validators'
import { FieldError, INPUT_CLASS, Notice, TextField } from './FormBits'
import { useCrewProblem } from './useCrewProblem'

const FIELDS = ['name', 'zone_id', 'department_id'] as const

export interface CrewDialogProps {
  /** null = create. */
  crew: Crew | null
  zones: readonly Zone[]
  departments: readonly Department[]
  onClose: () => void
}

interface Option {
  id: number
  name: string
  is_active: boolean
}

function OptionSelect({
  id,
  label,
  options,
  value,
  error,
  placeholder,
  onChange,
}: {
  id: string
  label: string
  options: readonly Option[]
  value: number | null
  error: Message | null | undefined
  placeholder: string
  onChange: (value: number) => void
}) {
  const { t } = useTranslation()
  const errorId = error ? `${id}-error` : undefined
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-label text-text">
        {label}
      </label>
      <select
        id={id}
        className={INPUT_CLASS}
        value={value ?? ''}
        aria-invalid={error ? true : undefined}
        aria-describedby={errorId}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        {value === null ? (
          <option value="" disabled>
            {placeholder}
          </option>
        ) : null}
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.is_active ? o.name : t('admin.crews.inactiveOption', { name: o.name })}
          </option>
        ))}
      </select>
      <FieldError id={errorId} message={error ?? null} />
    </div>
  )
}

/** R1: create `{name, zone_id, department_id}` or edit the same fields (PATCH diff). */
export function CrewDialog({ crew, zones, departments, onClose }: CrewDialogProps) {
  const { t } = useTranslation()
  const formId = useId()
  const editing = crew !== null
  const [name, setName] = useState(crew?.name ?? '')
  const [zoneId, setZoneId] = useState<number | null>(crew?.zone_id ?? null)
  const [departmentId, setDepartmentId] = useState<number | null>(crew?.department_id ?? null)
  const [submitted, setSubmitted] = useState(false)
  const { create, update } = useCrewMutations()
  const reload = useCrewsReload()
  const close = useCallback(() => onClose(), [onClose])
  const problem = useCrewProblem(FIELDS, close, reload)
  const pending = create.isPending || update.isPending

  const nameError = submitted ? validateName(name) : null
  const zoneError = submitted ? validateRequired(zoneId) : null
  const departmentError = submitted ? validateRequired(departmentId) : null
  const patch = editing ? crewPatch(crew, { name, zoneId, departmentId }) : null
  const unchanged = editing && patch === null
  const fieldOr = (key: string | null, name: string): Message | undefined => (key ? { key } : problem.field(name))

  const submit = () => {
    setSubmitted(true)
    if (validateName(name) || zoneId === null || departmentId === null) return
    problem.clear()
    const done = (title: string) => {
      problem.onSuccess()
      onClose()
      toast({ tone: 'success', title })
    }
    if (editing) {
      if (!patch) return
      update.mutate(
        { id: crew.id, body: patch },
        {
          onSuccess: () => done(t('admin.common.saved')),
          onError: problem.onError,
        },
      )
    } else {
      const body = {
        name: name.trim(),
        zone_id: zoneId,
        department_id: departmentId,
      }
      create.mutate(body, {
        onSuccess: () => done(t('admin.crews.added', { name: body.name })),
        onError: problem.onError,
      })
    }
  }

  return (
    <CpDialog
      open
      onOpenChange={(o) => (o ? undefined : onClose())}
      title={editing ? t('admin.crews.editTitle', { name: crew.name }) : t('admin.crews.createTitle')}
      footer={
        <>
          <CpButton variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </CpButton>
          <CpButton type="submit" form={formId} loading={pending} disabled={problem.waitSeconds > 0 || unchanged}>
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
        <TextField
          id={`${formId}-name`}
          label={t('admin.common.name')}
          maxLength={80}
          value={name}
          onChange={(e) => {
            setName(e.target.value)
            problem.clearField('name')
          }}
          error={fieldOr(nameError, 'name')}
        />
        <OptionSelect
          id={`${formId}-zone`}
          label={t('admin.crews.zone')}
          placeholder={t('admin.crews.chooseZone')}
          options={zones}
          value={zoneId}
          error={fieldOr(zoneError, 'zone_id')}
          onChange={(v) => {
            setZoneId(v)
            problem.clearField('zone_id')
          }}
        />
        <OptionSelect
          id={`${formId}-department`}
          label={t('admin.crews.department')}
          placeholder={t('admin.crews.chooseDepartment')}
          options={departments}
          value={departmentId}
          error={fieldOr(departmentError, 'department_id')}
          onChange={(v) => {
            setDepartmentId(v)
            problem.clearField('department_id')
          }}
        />
        <Notice message={problem.notice} />
      </form>
    </CpDialog>
  )
}
