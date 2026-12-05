#!/usr/bin/env bash
# Temporary public HTTPS URL for the demo gateway (Cloudflare Quick Tunnel, no account, ADR-013).
# Starts the demo stack's `tunnel` profile service and prints the https://*.trycloudflare.com URL.
# Testing use only: no uptime guarantee. Stop it with:
#   docker compose -f compose.yaml -f compose.demo.yaml --profile tunnel stop tunnel
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
dc() { docker compose -f compose.yaml -f compose.demo.yaml --profile tunnel "$@"; }
dc up -d tunnel
echo "waiting for the tunnel URL..."
for _ in $(seq 1 30); do
  url="$(dc logs tunnel 2>/dev/null | grep -Eo 'https://[a-z0-9-]+\.trycloudflare\.com' | tail -n 1 || true)"
  if [ -n "$url" ]; then
    echo "Public URL: $url"
    echo "Set PUBLIC_BASE_URL=$url in .env (and API_BASE_URL in the app env) if devices use it."
    exit 0
  fi
  sleep 2
done
echo "No tunnel URL after 60 s; check: docker compose -f compose.yaml -f compose.demo.yaml --profile tunnel logs tunnel" >&2
exit 1
