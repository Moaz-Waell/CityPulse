import { useMutation } from '@tanstack/react-query'
import { toSessionUser } from '@/shared/auth/authApi'
import { type SessionUser, useSession } from '@/shared/auth/session'
import { type LoginRequest, postLogin } from '../api/login'

/** Signs in and stores the session (access token in memory, refresh token in sessionStorage). */
export function useLogin() {
  const setSession = useSession((s) => s.setSession)
  return useMutation<SessionUser, unknown, LoginRequest>({
    mutationFn: async (credentials) => {
      const result = await postLogin(credentials)
      const user = toSessionUser(result.user)
      setSession({ accessToken: result.access_token, refreshToken: result.refresh_token, user })
      return user
    },
  })
}
