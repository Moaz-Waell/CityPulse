#!/usr/bin/env bash
# Status of every container.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
docker compose ps -a "$@"
