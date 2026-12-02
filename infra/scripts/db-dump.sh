#!/usr/bin/env bash
# Dump both databases (pg_dump custom format) into infra/backups/ (gitignored, never commit).
# Output: infra/backups/<timestamp>-identity_db.dump and <timestamp>-citypulse_db.dump
# Share offline only (ADR-013); dumps contain test PII.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
ts="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p infra/backups
for db in identity_db citypulse_db; do
  out="infra/backups/${ts}-${db}.dump"
  # --create: the dump also carries CREATE DATABASE, database-level grants and per-DB role settings
  docker compose exec -T postgres pg_dump -U postgres -d "$db" -Fc --create > "$out"
  echo "wrote $out ($(wc -c < "$out") bytes)"
done
echo "restore: make db-restore f=infra/backups/${ts}   (both)  or  f=<one .dump file>"
