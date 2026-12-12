import { CheckCircle } from '@phosphor-icons/react'
import { useCallback, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog, toast } from '@/shared/design-system'
import { STAFF_ROLES, type StaffMember, type StaffRole } from '../api/staffApi'
import { useStaffMutations, useStaffReload } from '../api/queries'
import { normalisePhone } from '../model/digits'
import type { Message } from '../model/problems'
import { validateFullName, validatePhone } from '../model/validators'
import { INPUT_CLASS, Notice, TextField } from './FormBits'
import { useStaffProblem } from './useStaffProblem'

const FIELDS = ['full_name', 'phone_number', 'role'] as const

/**
 * R3: create `{full_name, phone_number, role}` → 201 → a success panel telling the manager how the
 * new person sets a password. The phone number is shown here and in the table only (R4).
 */
export function StaffDialog({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const formId = useId()
  const [fullName, setFullName] = useState('')
  const [phone, setPhone] = useState('')
  const [role, setRole] = useState<StaffRole>('WORKER')
  const [submitted, setSubmitted] = useState(false)
  const [created, setCreated] = useState<StaffMember | null>(null)
  const { create } = useStaffMutations()
  const reload = useStaffReload()
  const close = useCallback(() => onClose(), [onClose])
  const problem = useStaffProblem(FIELDS, close, reload)

  const nameError = submitted ? validateFullName(fullName) : null
  const phoneError = submitted ? validatePhone(phone) : null
  const fieldOr = (key: string | null, name: string): Message | undefined => (key ? { key } : problem.field(name))

  const submit = () => {
    setSubmitted(true)
    if (validateFullName(fullName) || validatePhone(phone)) return
    problem.clear()
    create.mutate(
      { full_name: fullName.trim(), phone_number: normalisePhone(phone), role },
      {
        onSuccess: ({ user }) => {
          problem.onSuccess()
          setCreated(user)
          toast({
            tone: 'success',
            title: t('admin.staff.createdToast', { name: user.full_name }),
          })
        },
        onError: problem.onError,
      },
    )
  }

  if (created) {
    return (
      <CpDialog
        open
        onOpenChange={(o) => (o ? undefined : onClose())}
        title={t('admin.staff.createdTitle')}
        footer={<CpButton onClick={onClose}>{t('admin.staff.done')}</CpButton>}
      >
        <div className="flex flex-col gap-3" data-testid="staff-created">
          <p className="flex items-center gap-2 text-body text-text">
            <CheckCircle size={20} weight="fill" className="shrink-0 text-success" aria-hidden />
            <span>
              {created.full_name} · {t(`admin.staff.roles.${created.role}`)}
            </span>
          </p>
          <p dir="ltr" className="tnum self-start font-mono text-mono text-text">
            {created.phone_number}
          </p>
          <p className="text-body text-text-muted">{t('admin.staff.createdBody')}</p>
        </div>
      </CpDialog>
    )
  }

  return (
    <CpDialog
      open
      onOpenChange={(o) => (o ? undefined : onClose())}
      title={t('admin.staff.createTitle')}
      footer={
        <>
          <CpButton variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </CpButton>
          <CpButton type="submit" form={formId} loading={create.isPending} disabled={problem.waitSeconds > 0}>
            {problem.waitSeconds > 0 ? t('admin.common.wait', { seconds: problem.waitSeconds }) : t('admin.common.create')}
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
          label={t('admin.staff.fullName')}
          maxLength={100}
          autoComplete="off"
          value={fullName}
          onChange={(e) => {
            setFullName(e.target.value)
            problem.clearField('full_name')
          }}
          error={fieldOr(nameError, 'full_name')}
        />
        <TextField
          id={`${formId}-phone`}
          label={t('admin.staff.phone')}
          hint={t('admin.staff.phoneHint')}
          type="tel"
          inputMode="tel"
          autoComplete="off"
          dir="ltr"
          mono
          value={phone}
          onChange={(e) => {
            setPhone(e.target.value)
            problem.clearField('phone_number')
          }}
          error={fieldOr(phoneError, 'phone_number')}
        />
        <div className="flex flex-col gap-1">
          <label htmlFor={`${formId}-role`} className="text-label text-text">
            {t('admin.staff.role')}
          </label>
          <select
            id={`${formId}-role`}
            className={INPUT_CLASS}
            value={role}
            onChange={(e) => {
              setRole(e.target.value as StaffRole)
              problem.clearField('role')
            }}
          >
            {STAFF_ROLES.map((r) => (
              <option key={r} value={r}>
                {t(`admin.staff.roles.${r}`)}
              </option>
            ))}
          </select>
        </div>
        <Notice message={problem.notice} />
      </form>
    </CpDialog>
  )
}
