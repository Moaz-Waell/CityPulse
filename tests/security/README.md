# Live security checks (QA 5.3, P6-04)

Black-box and operator checks on the running compose stack (architecture.md §21.4). The checks that
need no Docker (role matrix, SAD contract) are in `backend/tests/{security,contract}`: `make contract`.

| Group | Must hold |
|---|---|
| Logs | no phone number, bearer or refresh token, presigned signature, SDP, ICE candidate or OTP in `docker compose logs` of any service. The one allowed line is the console SMS (`OTP for +20…NN: …`, masked number), and only with `APP_ENV=local` |
| Database | `pg_dump identity_db` has phone numbers only in `users.phone_number` and, by design, `otp_attempts.phone_number` (architecture.md §15); no National ID digits; `audit_log` and the status histories are insert-only for the runtime logins |
| Storage | anonymous, tampered and 16-minute-old URLs → `403`; links last 900 s; `kyc-private` objects are encrypted (SSE-S3) |
| Gateway | `404`, `413`, `429` and a stopped service answer problem+json |

## Run

```bash
make keys                # once; also creates minio_kms_secret_key
CONFIRM=yes make reset   # DELETES all local data; optional, but the evidence runs start from it
make security            # about 1 minute
```

Skipped unless `CP_BASE_URL` is set (`make security` sets `http://localhost:8080`). The suite stops and
starts `civic` at the end, and the login burst blocks logins from this machine for up to a minute. Do
not run it beside the app or the load tests.

## The e-KYC part

The National ID and SSE checks need a real encrypted record, so Ali submits the local demo card. Put
these in the gitignored `local/kyc-demo/` (real ID cards never enter this folder or the repository):

- `demo_front.png`, `demo_back.png`: made by `backend/packages/worker/tools/make_demo_card.py`
- `selfie.jpeg`: a selfie of the person on the demo card
- `national_id.txt`: the 14 ASCII digits of that demo card (or set `CP_DEMO_NATIONAL_ID`)

The digits are read at run time and never printed or recorded. The worker confirms that they are the
number it encrypted, so a wrong file fails instead of passing. At the end Ali is re-seeded to
`UNVERIFIED`. Without these files the two checks are reported as **NOT EXERCISED**, never as passed.

## Evidence

`docs/m3/qa/qa53/results.md` (last full run) and one raw JSON per run: counts, status codes and
verdicts only.
