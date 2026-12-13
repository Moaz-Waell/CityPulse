# QA 5.3 live security results (`make security`, P6-04)

Written by `tests/security/conftest.py` at the end of each full run. Counts, status codes and verdicts only: no matched text, token, phone number, URL or National ID.

Run `20261213T103821Z` (UTC), raw data: [`qa53-20261213T103821Z.json`](qa53-20261213T103821Z.json).

| Group | Check | Result | Measured |
|---|---|---|---|
| Flow | report, triage, SOS to close, OTP request, e-KYC with the local demo card | PASSED | sos=CLOSED, otp_request=202, kyc_uploads=[200, 200, 200], kyc=VERIFIED |
| Logs | every pattern finds a planted leak | PASSED | patterns=7, missed=0 |
| Logs | `docker compose logs` of 14 services | PASSED | lines=724, leaks=0, where=none, console_sms_lines=1, app_env=local |
| Database | `pg_dump identity_db`: phone numbers only in `users.phone_number` and, by design, `otp_attempts.phone_number` | PASSED | seeded_in_users=11/11, seeded_elsewhere=0, columns=['otp_attempts.phone_number', 'users.phone_number'], outside_table_data=0 |
| Database | `pg_dump identity_db`: no National ID digits; `national_id_encrypted` is ciphertext | PASSED | kyc=VERIFIED, ciphertext_bytes=42, decrypts_to_the_number_searched=True, plaintext_matches=0, ascii_digit_rows=0 |
| Database | runtime logins cannot `UPDATE` or `DELETE` the 5 insert-only tables | PASSED | permission_denied=10/10, rows_written_by_the_services=[11, 11, 19, 8, 10] |
| Storage | civic photo in `media` | PASSED | expires_s=900, presigned=200, anonymous=403 AccessDenied: Access Denied., one_signature_character_changed=403 SignatureDoesNotMatch: The request signature we calculated does not match the signature you provided. Check your key and signing method., dated_16_min_ago=403 AccessDenied: Request has expired |
| Storage | ID card photo in `kyc-private` | PASSED | presigned_put=[200, 200, 200], expires_s=['900'], anonymous=403 AccessDenied: Access Denied., mc_stat_sse=AES256 |
| Gateway | unknown `/api/*` path | PASSED | status=404, code=NOT_FOUND |
| Gateway | SOS with a 20 KB body | PASSED | status=413, code=PAYLOAD_TOO_LARGE |
| Gateway | login burst | PASSED | status=429, code=RATE_LIMITED, after_requests=7 |
| Gateway | 429 carries `Retry-After` (SAD Table 4.9) | KNOWN GAP (xfail) | retry_after=missing |
| Gateway | problem bodies of the gateway carry `trace_id` (SAD §4.7) | KNOWN GAP (xfail) | in_body=False, in_x_request_id_header=True |
| Gateway | `docker compose stop civic` | PASSED | status=503, code=SERVICE_UNAVAILABLE, civic_back=True |
| Gateway | 503 carries `Retry-After` (SAD Table 4.9) | KNOWN GAP (xfail) | retry_after=missing |
