#!/usr/bin/env bash
# DELETE all local data (postgres, redis, minio volumes) and start fresh.
# Non-interactive: CONFIRM=yes bash infra/scripts/reset.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
if [ "${CONFIRM:-}" != "yes" ]; then
  printf 'This deletes ALL local CityPulse data (docker compose down -v). Type "reset" to continue: '
  read -r answer
  [ "$answer" = "reset" ] || { echo "aborted"; exit 1; }
fi
docker compose down -v --remove-orphans
docker compose up -d --build
echo "reset done (seed: make seed, added in P1-02)"
