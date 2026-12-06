import { DeviceMobile, SignOut } from '@phosphor-icons/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { logout } from '@/shared/auth/authApi'
import { useSession } from '@/shared/auth/session'
import { CpButton } from '@/shared/design-system'

/** Signed in as CITIZEN or WORKER: the console is not for them; point to the mobile app. */
export function UseMobileAppPage() {
  const { t } = useTranslation()
  const user = useSession((s) => s.user)
  const [signingOut, setSigningOut] = useState(false)

  return (
    <main className="flex min-h-dvh items-start justify-start bg-bg px-10 py-20 text-text">
      <section className="flex w-full max-w-dialog flex-col gap-4" aria-labelledby="mobile-title">
        <DeviceMobile size={48} className="text-text-muted" aria-hidden />
        <h1 id="mobile-title" className="text-h1">
          {t('pages.useMobileApp.title')}
        </h1>
        <p className="text-body text-text-muted">{t('pages.useMobileApp.help')}</p>
        {user ? <p className="text-body text-text">{t('auth.signedInAs', { name: user.fullName })}</p> : null}
        <div>
          <CpButton
            variant="secondary"
            icon={SignOut}
            loading={signingOut}
            onClick={() => {
              setSigningOut(true)
              void logout()
            }}
          >
            {t('auth.logout')}
          </CpButton>
        </div>
      </section>
    </main>
  )
}
