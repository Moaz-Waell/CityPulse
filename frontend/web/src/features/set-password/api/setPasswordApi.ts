import type { components } from '@/shared/api/generated/openapi-identity'
import { http } from '@/shared/api/http'

type Schemas = components['schemas']

export type OtpRequest = Schemas['OtpRequest']
export type OtpRequestResponse = Schemas['OtpRequestResponse']
export type PasswordResetRequest = Schemas['PasswordResetRequest']

/**
 * POST /api/identity/otp/request `{phone_number, purpose: RESET}` → 202 `{otp_id, expires_in,
 * resend_after}`. Public (no bearer, a 401 is never refreshed). The same 202 comes back for an
 * unknown number, so the page never learns whether an account exists (§15, §16).
 */
export const requestResetCode = (phoneNumber: string) =>
  http<OtpRequestResponse>('/identity/otp/request', {
    method: 'POST',
    body: { phone_number: phoneNumber, purpose: 'RESET' } satisfies OtpRequest,
    auth: false,
  })

/** POST /api/identity/auth/password-reset `{otp_id, code, new_password}` → 204. Public. */
export const resetPassword = (body: PasswordResetRequest) =>
  http<void>('/identity/auth/password-reset', {
    method: 'POST',
    body,
    auth: false,
  })
