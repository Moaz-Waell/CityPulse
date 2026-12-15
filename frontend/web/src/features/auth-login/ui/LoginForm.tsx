import { SignIn, WarningCircle } from '@phosphor-icons/react'
import { type FormEvent, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { SessionUser } from '@/shared/auth/session'
import { CpButton } from '@/shared/design-system'
import { toAsciiDigits } from '@/shared/lib/digits'
import { loginErrorKey } from '../model/problemMessage'
import { useLogin } from '../model/useLogin'

interface LoginFormProps {
  /** Called once the session is stored; the page decides where to go. */
  onSignedIn: (user: SessionUser) => void
}

const FIELD =
  'h-10 w-full rounded-md border border-border-strong bg-surface px-3 text-body text-text ' +
  'placeholder:text-text-muted focus-visible:focus-ring aria-[invalid=true]:border-danger'

/** Staff sign-in: phone number + password (POST /api/identity/auth/login). */
export function LoginForm({ onSignedIn }: LoginFormProps) {
  const { t } = useTranslation()
  const id = useId()
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const login = useLogin()
  const errorKey = login.isError ? loginErrorKey(login.error) : null

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (login.isPending) return
    login.mutate({ phone_number: toAsciiDigits(phone).trim(), password }, { onSuccess: onSignedIn })
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={submit} noValidate aria-describedby={errorKey ? `${id}-error` : undefined}>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-phone`} className="text-label text-text">
          {t('auth.login.phoneLabel')}
        </label>
        <input
          id={`${id}-phone`}
          name="phone_number"
          type="tel"
          inputMode="tel"
          autoComplete="username"
          dir="ltr"
          required
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          aria-invalid={errorKey ? true : undefined}
          aria-describedby={`${id}-phone-help`}
          className={FIELD}
        />
        <p id={`${id}-phone-help`} className="text-caption text-text-muted">
          {t('auth.login.phoneHelp')}
        </p>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-password`} className="text-label text-text">
          {t('auth.login.passwordLabel')}
        </label>
        <input
          id={`${id}-password`}
          name="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={errorKey ? true : undefined}
          className={FIELD}
        />
      </div>
      {errorKey ? (
        <p id={`${id}-error`} role="alert" className="flex items-start gap-2 text-body text-danger">
          <WarningCircle size={20} className="shrink-0" aria-hidden />
          {t(errorKey)}
        </p>
      ) : null}
      <div>
        <CpButton type="submit" icon={SignIn} loading={login.isPending} disabled={!phone.trim() || !password}>
          {t('auth.login.submit')}
        </CpButton>
      </div>
      <Link to="/set-password" className="self-start text-body text-primary underline-offset-4 hover:underline focus-visible:focus-ring">{t('setPassword.loginLink')}</Link>
    </form>
  )
}
