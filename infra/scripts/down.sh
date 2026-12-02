#!/usr/bin/env bash
# Stop the stack (keeps volumes). Use reset.sh to delete local data.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
docker compose down "$@"
