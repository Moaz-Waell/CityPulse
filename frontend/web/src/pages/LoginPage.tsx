import { useTranslation } from 'react-i18next'
import { Navigate, useLocation, useNavigate } from 'react-router'
import { LoginForm } from '@/features/auth-login'
import { canOpen, homePathFor } from '@/shared/auth/roles'
import { type SessionUser, useSession } from '@/shared/auth/session'

function targetFor(user: SessionUser, from: unknown): string {
  return typeof from === 'string' && canOpen(user.role, from) ? from : homePathFor(user.role)
}

/** Staff sign-in (light theme). DISPATCHER → /dispatcher, MANAGER → /civic, others → mobile app. */
export function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: unknown } | null)?.from
  const status = useSession((s) => s.status)
  const user = useSession((s) => s.user)

  if (status === 'restoring') return null
  if (user) return <Navigate to={targetFor(user, from)} replace />

  return (
    <main className="flex min-h-dvh items-start justify-start bg-bg px-10 py-20 text-text">
      <section className="flex w-full max-w-dialog flex-col gap-6" aria-labelledby="login-title">
        <div className="flex flex-col gap-2">
          <p className="text-label text-text-muted">
            {t('app.name')} {t('app.console')}
          </p>
          <h1 id="login-title" className="text-h1">
            {t('pages.login.title')}
          </h1>
          <p className="text-body text-text-muted">{t('pages.login.help')}</p>
        </div>
        <LoginForm onSignedIn={(signedIn) => void navigate(targetFor(signedIn, from), { replace: true })} />
      </section>
    </main>
  )
}
