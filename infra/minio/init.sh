#!/bin/sh
# CityPulse MinIO bootstrap (P0-01, R5) - one-shot `minio-init` job (image pgsty/mc), runs on
# every `docker compose up`; idempotent.
#   - buckets kyc-private and media (SAD Table 3.19), both private (no anonymous access)
#   - kyc-private encrypts every new object at rest (SSE-S3, key minio_kms_secret_key; P6-04 R5)
#   - CORS: MinIO does not implement per-bucket CORS (PutBucketCors -> NotImplemented); it is
#     server-wide, set by MINIO_API_CORS_ALLOW_ORIGIN on the `minio` service in compose.yaml
#     (localhost, LAN ranges, *.trycloudflare.com). Native apps send no Origin header.
# Root credentials come from Docker secret files; they are passed to mc through MC_HOST_<alias>
# (environment), never as command-line arguments, and never printed.
set -eu

SECRETS_DIR="${SECRETS_DIR:-/run/secrets}"
MINIO_URL="${MINIO_URL:-http://minio:9000}"
BUCKETS="kyc-private media"

user="$(tr -d '\r\n' < "$SECRETS_DIR/minio_root_user")"
pass="$(tr -d '\r\n' < "$SECRETS_DIR/minio_root_password")"
scheme="${MINIO_URL%%://*}"
hostport="${MINIO_URL#*://}"
export MC_CONFIG_DIR=/tmp/.mc
export MC_HOST_cp="${scheme}://${user}:${pass}@${hostport}"
unset user pass

# minio is "healthy" before we start (compose depends_on), but retry briefly anyway
i=0
until mc ready cp >/dev/null 2>&1; do
  i=$((i + 1))
  if [ "$i" -ge 30 ]; then echo "minio-init: MinIO not ready after 30 tries" >&2; exit 1; fi
  sleep 1
done

for b in $BUCKETS; do
  mc mb --ignore-existing "cp/$b" >/dev/null
  mc anonymous set none "cp/$b" >/dev/null
  echo "minio-init: bucket $b ready (private, no anonymous access)"
done

# Idempotent. Fails when the server has no KMS key.
if ! mc encrypt set sse-s3 cp/kyc-private >/dev/null; then
  echo "minio-init: cannot turn on SSE-S3 for kyc-private. Is the secret minio_kms_secret_key there? Run 'make keys', then 'docker compose up -d'." >&2
  exit 1
fi
echo "minio-init: bucket kyc-private encrypts new objects (SSE-S3)"

echo "minio-init: done"
