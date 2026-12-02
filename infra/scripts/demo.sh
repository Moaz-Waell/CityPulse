#!/usr/bin/env bash
# Demo stack on the presenter's laptop (ADR-013): built images, live providers, no dev override.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
# Warn (do not fail) when live-provider settings are missing from .env
for v in NOMINATIM_CONTACT_EMAIL SMS_GATEWAY_URL; do
  if ! grep -Eq "^${v}=.+" .env 2>/dev/null && [ -z "${!v:-}" ]; then
    echo "warning: $v is not set (.env); the live provider will not work" >&2
  fi
done
docker compose -f compose.yaml -f compose.demo.yaml up -d --build "$@"
