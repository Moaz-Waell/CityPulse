# infra/secrets/ — Docker secret files (never committed)

Everything in this folder except this README and `.gitkeep` is gitignored. The repo is public:
never commit, paste, log or screenshot these files.

## Generate

```bash
make keys                              # or: bash infra/scripts/gen-keys.sh
pwsh -File infra/scripts/gen-keys.ps1  # Windows without bash (PowerShell 7+, or 5.1 with openssl)
```

Both scripts write identical files. They are idempotent: existing files are kept. To regenerate
everything use `make keys FORCE=1` / `gen-keys.sh --force` / `gen-keys.ps1 -Force`, then
`make reset`. PostgreSQL logins are created only on the first start of an empty `pgdata`
volume, so new DB passwords need a fresh volume.

`fcm-service-account.json` is **never** overwritten, not even with `--force`. If it is missing,
the scripts write the placeholder `{}` (push then stays disabled). Copy the real Firebase key
from the team secrets file over it for the demo.

## Files

Compose mounts each file at `/run/secrets/<secret name>`, and only into the containers listed
below (CLAUDE.md §6).

| File | Secret name | Content | Read by |
|---|---|---|---|
| `jwt_private.pem` | `jwt_private` | RSA 3072 private key, PKCS#8 PEM (RS256 signing) | identity |
| `jwt_public.pem` | `jwt_public` | Matching public key, SPKI PEM | identity, civic, emergency |
| `aes_key` | `aes_key` | 32 random bytes, base64 (AES-256-GCM for KYC fields) | worker |
| `hmac_key` | `hmac_key` | 32 random bytes, base64 | worker |
| `postgres_admin_password` | same | Admin login (`postgres`); migrations + init | postgres, migrate-* jobs, seed |
| `identity_svc_password` | same | Login `identity_svc` → `identity_db` | postgres (init), identity, worker |
| `civic_svc_password` | same | Login `civic_svc` → schema `civic` | postgres (init), civic, worker |
| `emergency_svc_password` | same | Login `emergency_svc` → schema `emergency`, SELECT only | postgres (init), emergency |
| `emergency_archive_password` | same | Login `emergency_archive` → schema `emergency`, read/write | postgres (init), worker |
| `redis_password` | same | Redis `requirepass` | redis, identity, civic, emergency, worker |
| `minio_root_user` | same | MinIO root user | minio, minio-init, identity, civic, emergency, worker, seed |
| `minio_root_password` | same | MinIO root password | same as above |
| `fcm-service-account.json` | `fcm_service_account` | Firebase service account (placeholder `{}` until replaced) | worker |
| `minio_kms_secret_key` | same | MinIO KMS key for SSE-S3 on `kyc-private`, created by `make keys` (format `minio-kms:<base64 of 32 bytes>`); never commit it | minio |

Passwords are 48 hex characters (192 bits) with no trailing newline. Readers strip whitespace

## Permissions

The files are created world-readable (`0644`) because the containers read them as non-root
users (`postgres`, `app` uid 10001). Protect the folder through your user account; do not copy
it to shared drives.
