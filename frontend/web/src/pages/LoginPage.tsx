import { SignIn } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { CpButton } from '@/shared/design-system'

/** Placeholder: real phone + OTP sign-in for staff comes with P1-03. */
export function LoginPage() {
  const { t } = useTranslation()
  return (
    <main className="flex min-h-dvh items-start justify-start bg-bg px-10 py-20 text-text">
      <section className="flex w-full max-w-dialog flex-col gap-4" aria-labelledby="login-title">
        <h1 id="login-title" className="text-h1">
          {t('pages.login.title')}
        </h1>
        <p className="text-body text-text-muted">{t('pages.login.help')}</p>
        <p className="text-caption text-text-muted">{t('pages.login.pending')}</p>
        <div>
          <CpButton icon={SignIn} disabled>
            {t('pages.login.title')}
          </CpButton>
        </div>
      </section>
    </main>
  )
}
