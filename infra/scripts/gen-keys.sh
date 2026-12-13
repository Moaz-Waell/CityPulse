#!/usr/bin/env bash
# CityPulse secrets generator (P0-01, R8). Usage: bash infra/scripts/gen-keys.sh [--force]
#
# Writes every Docker secret file into infra/secrets/ (gitignored). Idempotent: a file that
# already exists is kept unless --force is given. fcm-service-account.json is NEVER overwritten
# (not even with --force) because it may be the real Firebase key. minio_kms_secret_key is never
# overwritten either: without the old key every encrypted object in kyc-private is unreadable.
# Needs: openssl (Git for Windows ships one). Windows without bash: infra/scripts/gen-keys.ps1.
# Values are never printed. SECRETS_DIR overrides the target folder (tests use a temp folder).
# If `docker compose up` ran before this script, Docker created a DIRECTORY at every missing secret
# path: an empty one is removed and replaced by the file; a non-empty one stops the script (P1-06).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIR="${SECRETS_DIR:-$ROOT/infra/secrets}"
FORCE=0
case "${1:-}" in
  --force) FORCE=1 ;;
  "") ;;
  *) echo "usage: $0 [--force]" >&2; exit 2 ;;
esac

command -v openssl >/dev/null 2>&1 || { echo "openssl not found (install it or use gen-keys.ps1)" >&2; exit 1; }
mkdir -p "$DIR"
umask 022   # containers run as non-root users (postgres, app uid 10001) and must read the files

created=0
kept=0
# Every file compose.yaml mounts as a secret
SECRETS=(jwt_private.pem jwt_public.pem aes_key hmac_key postgres_admin_password
         identity_svc_password civic_svc_password emergency_svc_password emergency_archive_password
         redis_password minio_root_password minio_root_user minio_kms_secret_key
         fcm-service-account.json)

# clear_dir <file>: a directory at a secret path (Docker creates one for a missing bind source) is
# removed if empty; a non-empty one is an error, never deleted.
clear_dir() {
  if [ -d "$DIR/$1" ]; then
    if [ -z "$(ls -A "$DIR/$1")" ]; then
      rmdir "$DIR/$1"
      echo "  removed empty directory $1 (created by Docker)"
    else
      echo "error: $DIR/$1 is a directory with files in it, not a secret file." >&2
      echo "       Move its contents away, delete it, then run 'make keys' again." >&2
      exit 1
    fi
  fi
}

# check <file>: the secret must now be a regular, non-empty file
check() {
  if [ ! -f "$DIR/$1" ] || [ ! -s "$DIR/$1" ]; then
    echo "error: $1 was not written (not a regular non-empty file)" >&2
    exit 1
  fi
}

# want <file>: 0 if the file must be (re)written now
want() {
  clear_dir "$1"
  if [ -f "$DIR/$1" ] && [ -s "$DIR/$1" ] && [ "$FORCE" -eq 0 ]; then
    echo "  kept     $1"
    kept=$((kept + 1))
    return 1
  fi
  return 0
}

# write <file> <value>: atomic write, no trailing newline
write() {
  printf '%s' "$2" > "$DIR/$1.tmp"
  mv -f "$DIR/$1.tmp" "$DIR/$1"
  echo "  created  $1"
  created=$((created + 1))
}

# 48 hex chars = 192 bits; URL-safe, no quoting issues in SQL/redis.conf/MinIO
random_hex() { openssl rand -hex 24; }

echo "secrets dir: ${SECRETS_DIR:-infra/secrets}"

# Clear Docker-created directories first, so a non-empty one stops the script before any write
for f in "${SECRETS[@]}"; do clear_dir "$f"; done

# JWT RS256 key pair (RSA 3072, PKCS#8 private / SPKI public, PEM)
if want jwt_private.pem; then
  openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$DIR/jwt_private.pem.tmp" 2>/dev/null
  openssl pkey -in "$DIR/jwt_private.pem.tmp" -pubout -out "$DIR/jwt_public.pem.tmp" 2>/dev/null
  mv -f "$DIR/jwt_private.pem.tmp" "$DIR/jwt_private.pem"
  mv -f "$DIR/jwt_public.pem.tmp" "$DIR/jwt_public.pem"
  echo "  created  jwt_private.pem + jwt_public.pem"
  created=$((created + 2))
elif [ ! -s "$DIR/jwt_public.pem" ]; then
  # private key kept: re-derive the matching public key, never a new pair
  openssl pkey -in "$DIR/jwt_private.pem" -pubout -out "$DIR/jwt_public.pem.tmp" 2>/dev/null
  mv -f "$DIR/jwt_public.pem.tmp" "$DIR/jwt_public.pem"
  echo "  created  jwt_public.pem (derived from the kept private key)"
  created=$((created + 1))
else
  echo "  kept     jwt_public.pem"
  kept=$((kept + 1))
fi

# AES-256-GCM key and HMAC key: 32 random bytes, base64
for f in aes_key hmac_key; do
  if want "$f"; then write "$f" "$(openssl rand -base64 32)"; fi
done

# Passwords
for f in postgres_admin_password identity_svc_password civic_svc_password \
         emergency_svc_password emergency_archive_password redis_password minio_root_password; do
  if want "$f"; then write "$f" "$(random_hex)"; fi
done

# MinIO root user (not a password, but kept with the secrets)
if want minio_root_user; then write minio_root_user "citypulse-$(openssl rand -hex 4)"; fi

# MinIO static KMS key for SSE-S3 (P6-04 R5): "<key name>:<base64 of 32 bytes>". Never overwritten.
if [ -s "$DIR/minio_kms_secret_key" ] && [ -f "$DIR/minio_kms_secret_key" ]; then
  echo "  kept     minio_kms_secret_key (never overwritten)"
  kept=$((kept + 1))
else
  write minio_kms_secret_key "minio-kms:$(openssl rand -base64 32)"
fi

# FCM service account: empty placeholder only if missing; never overwritten
clear_dir fcm-service-account.json
if [ -e "$DIR/fcm-service-account.json" ]; then
  echo "  kept     fcm-service-account.json (never overwritten)"
  kept=$((kept + 1))
else
  printf '{}' > "$DIR/fcm-service-account.json"
  echo "  created  fcm-service-account.json (placeholder {} - push stays disabled until the real key is copied in)"
  created=$((created + 1))
fi

for f in "${SECRETS[@]}"; do check "$f"; done

echo "done: $created created, $kept kept"
