import { useTranslation } from 'react-i18next'
import { SetPasswordForm } from '@/features/set-password'

/**
 * `/set-password` (P6-06 R5): public, login surface (light theme, no language switch: it opens in
 * the saved language). Staff set a first password or reset one with the OTP `RESET` flow.
 */
export function SetPasswordPage() {
  const { t } = useTranslation()
  return (
    <main className="flex min-h-dvh items-start justify-start bg-bg px-10 py-20 text-text">
      <section className="flex w-full max-w-dialog flex-col gap-6" aria-labelledby="set-password-title">
        <div className="flex flex-col gap-2">
          <p className="text-label text-text-muted">
            {t('app.name')} {t('app.console')}
          </p>
          <h1 id="set-password-title" className="text-h1">
            {t('setPassword.title')}
          </h1>
          <p className="text-body text-text-muted">{t('setPassword.help')}</p>
        </div>
        <SetPasswordForm />
      </section>
    </main>
  )
}
