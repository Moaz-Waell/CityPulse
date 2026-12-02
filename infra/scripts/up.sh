#!/usr/bin/env bash
# Build + start the local stack (compose.yaml + auto-loaded compose.override.yaml). Extra args go to compose.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
docker compose up -d --build "$@"
