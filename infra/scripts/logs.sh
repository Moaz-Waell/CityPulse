#!/usr/bin/env bash
# Follow logs: bash infra/scripts/logs.sh [service...]   (make logs s=civic)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
docker compose logs -f --tail=200 "$@"
