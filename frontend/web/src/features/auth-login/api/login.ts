import { http } from '@/shared/api/http'
import type { components } from '@/shared/api/generated/openapi-identity'

export type LoginRequest = components['schemas']['LoginRequest']
export type LoginResponse = components['schemas']['LoginResponse']

/** POST /api/identity/auth/login. Public: no bearer, and a 401 is never turned into a refresh. */
export function postLogin(body: LoginRequest): Promise<LoginResponse> {
  return http<LoginResponse>('/identity/auth/login', { method: 'POST', body, auth: false })
}
