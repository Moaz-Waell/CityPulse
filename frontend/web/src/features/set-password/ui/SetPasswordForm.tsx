import { ArrowCounterClockwise, CheckCircle, Info, PaperPlaneTilt, SignIn } from '@phosphor-icons/react'
import { useMutation } from '@tanstack/react-query'
import { type FormEvent, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useRetryCountdown } from '@/shared/api/retryWait'
import { CpButton } from '@/shared/design-system'
import { requestResetCode, resetPassword } from '../api/setPasswordApi'
import { normalisePhone } from '../model/digits'
import { describeResetProblem, type Message, type ResetField } from '../model/problems'
import { useCountdown } from '../model/useCountdown'
import { normaliseCode, validateCode, validateConfirm, validatePassword, validatePhone } from '../model/validators'
import { Notice, TextField } from './FormBits'
import { messageText } from './messages'

type Step = 'phone' | 'code' | 'done'
type FieldErrors = Partial<Record<ResetField | 'confirm', Message>>

/**
 * R5: two-step OTP `RESET` flow. Step 1 asks for a code (the answer never says whether the number
 * has an account); step 2 sends code + new password. `410` / too many wrong codes → back to step 1;
 * `429 OTP_LIMIT` / `503` → the §18 wait; "Resend code" after `resend_after` seconds replaces the
 * `otp_id` and clears the code field.
 */
export function SetPasswordForm() {
  const { t } = useTranslation()
  const id = useId()
  const [step, setStep] = useState<Step>('phone')
  const [phone, setPhone] = useState('')
  const [otpId, setOtpId] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<FieldErrors>({})
  const [notice, setNotice] = useState<Message | null>(null)
  const [info, setInfo] = useState<Message | null>(null)
  const wait = useRetryCountdown()
  const resend = useCountdown()

  const request = useMutation({
    mutationFn: (phoneNumber: string) => requestResetCode(phoneNumber),
  })
  const reset = useMutation({ mutationFn: resetPassword })

  const clearField = (field: keyof FieldErrors) =>
    setErrors((e) => {
      if (!e[field]) return e
      const next = { ...e }
      delete next[field]
      return next
    })

  const onProblem = (error: unknown, at: 'request' | 'reset') => {
    const p = describeResetProblem(error, at)
    if (p.kind === 'field') {
      setErrors({ [p.field]: p.message })
      if (p.field === 'phone_number') setStep('phone')
      return
    }
    if (p.kind === 'restart') {
      setStep('phone')
      setOtpId(null)
      setCode('')
      setInfo(null)
    }
    if (p.kind === 'wait') wait.start(error)
    setNotice(p.message)
  }

  const sendCode = (again: boolean) => {
    const phoneError = validatePhone(phone)
    if (phoneError) {
      setErrors({ phone_number: { key: phoneError } })
      return
    }
    setErrors({})
    setNotice(null)
    request.mutate(normalisePhone(phone), {
      onSuccess: (res) => {
        wait.reset()
        setOtpId(res.otp_id)
        setCode('')
        resend.start(res.resend_after)
        setInfo({ key: again ? 'setPassword.resent' : 'setPassword.sent' })
        setStep('code')
      },
      onError: (error) => onProblem(error, 'request'),
    })
  }

  const submitPassword = () => {
    const next: FieldErrors = {}
    const codeError = validateCode(code)
    const passwordError = validatePassword(password)
    const confirmError = validateConfirm(password, confirm)
    if (codeError) next.code = { key: codeError }
    if (passwordError) next.new_password = { key: passwordError }
    else if (confirmError) next.confirm = { key: confirmError }
    setErrors(next)
    if (Object.keys(next).length > 0 || !otpId) return
    setNotice(null)
    reset.mutate(
      { otp_id: otpId, code: normaliseCode(code), new_password: password },
      {
        onSuccess: () => {
          wait.reset()
          setPassword('')
          setConfirm('')
          setStep('done')
        },
        onError: (error) => onProblem(error, 'reset'),
      },
    )
  }

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (step === 'phone' && !request.isPending) sendCode(false)
    if (step === 'code' && !reset.isPending) submitPassword()
  }

  const waiting = wait.seconds > 0
  const waitLabel = t('setPassword.wait', { seconds: wait.seconds })

  if (step === 'done') {
    return (
      <div className="flex flex-col gap-4" data-testid="set-password-done">
        <p role="status" className="flex items-start gap-2 text-body text-text">
          <CheckCircle size={20} weight="fill" className="shrink-0 text-success" aria-hidden />
          {t('setPassword.done')}
        </p>
        <div>
          <Link
            to="/login"
            className="inline-flex h-10 items-center gap-2 rounded-md bg-primary px-4 text-label text-on-primary hover:bg-primary-hover focus-visible:focus-ring"
          >
            <SignIn size={20} aria-hidden />
            {t('setPassword.toLogin')}
          </Link>
        </div>
      </div>
    )
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={onSubmit} noValidate>
      <p className="text-label text-text-muted">{t('setPassword.step', { n: step === 'phone' ? 1 : 2 })}</p>
      {step === 'phone' ? (
        <TextField
          id={`${id}-phone`}
          name="phone_number"
          label={t('setPassword.phone')}
          hint={t('setPassword.phoneHint')}
          type="tel"
          inputMode="tel"
          autoComplete="username"
          dir="ltr"
          value={phone}
          onChange={(e) => {
            setPhone(e.target.value)
            clearField('phone_number')
          }}
          error={errors.phone_number ?? null}
        />
      ) : (
        <>
          {info ? (
            <p role="status" className="flex items-start gap-2 text-body text-text">
              <Info size={20} className="shrink-0 text-info" aria-hidden />
              {messageText(t, info)}
            </p>
          ) : null}
          <TextField
            id={`${id}-code`}
            name="code"
            label={t('setPassword.code')}
            hint={t('setPassword.codeHint')}
            inputMode="numeric"
            autoComplete="one-time-code"
            dir="ltr"
            mono
            maxLength={12}
            value={code}
            onChange={(e) => {
              setCode(e.target.value)
              clearField('code')
            }}
            error={errors.code ?? null}
          />
          <TextField
            id={`${id}-password`}
            name="new_password"
            type="password"
            label={t('setPassword.newPassword')}
            hint={t('setPassword.passwordHint')}
            autoComplete="new-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value)
              clearField('new_password')
              clearField('confirm')
            }}
            error={errors.new_password ?? null}
          />
          <TextField
            id={`${id}-confirm`}
            name="confirm_password"
            type="password"
            label={t('setPassword.confirmPassword')}
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => {
              setConfirm(e.target.value)
              clearField('confirm')
            }}
            error={errors.confirm ?? null}
          />
        </>
      )}
      <Notice message={notice} />
      <div className="flex flex-wrap items-center gap-3">
        {step === 'phone' ? (
          <CpButton type="submit" icon={PaperPlaneTilt} loading={request.isPending} disabled={waiting || !phone.trim()}>
            {waiting ? waitLabel : t('setPassword.sendCode')}
          </CpButton>
        ) : (
          <>
            <CpButton type="submit" loading={reset.isPending} disabled={waiting}>
              {waiting ? waitLabel : t('setPassword.submit')}
            </CpButton>
            <CpButton
              variant="secondary"
              icon={ArrowCounterClockwise}
              loading={request.isPending}
              disabled={resend.seconds > 0 || waiting}
              onClick={() => sendCode(true)}
            >
              {resend.seconds > 0 ? t('setPassword.resendIn', { seconds: resend.seconds }) : t('setPassword.resend')}
            </CpButton>
            <CpButton
              variant="ghost"
              onClick={() => {
                setStep('phone')
                setOtpId(null)
                setCode('')
                setErrors({})
                setNotice(null)
                setInfo(null)
              }}
            >
              {t('setPassword.otherNumber')}
            </CpButton>
          </>
        )}
      </div>
      <Link to="/login" className="self-start text-body text-primary underline-offset-4 hover:underline focus-visible:focus-ring">
        {t('setPassword.backToLogin')}
      </Link>
    </form>
  )
}
