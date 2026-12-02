#!/usr/bin/env bash
# AGENTS.md must be an exact copy of CLAUDE.md (CI checks it).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
cp CLAUDE.md AGENTS.md
echo "AGENTS.md synced from CLAUDE.md"
