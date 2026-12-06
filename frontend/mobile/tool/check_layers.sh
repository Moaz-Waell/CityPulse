#!/usr/bin/env bash
# Layer check (CLAUDE.md §7.2): every domain/ folder under lib/features is pure Dart,
# at any depth (e.g. lib/features/onboarding/account/domain/ too).
# Fails if a domain file imports Flutter, dio, Riverpod, flutter_webrtc or MapLibre.
# Run from frontend/mobile:  bash tool/check_layers.sh
set -euo pipefail

cd "$(dirname "$0")/.."

forbidden='package:(flutter|flutter_riverpod|riverpod|riverpod_annotation|hooks_riverpod|dio|flutter_webrtc|maplibre|maplibre_gl|material_ui)/'

if [ ! -d lib/features ]; then
  echo "check_layers: lib/features not found" >&2
  exit 2
fi

violations=$(grep -rnE "^\s*(import|export)\s+['\"]${forbidden}" lib/features --include='*.dart' \
  | grep -E '^lib/features/.+/domain/' || true)

if [ -n "$violations" ]; then
  echo "Layer violation: domain/ must be pure Dart (no flutter, dio, riverpod, flutter_webrtc, maplibre):" >&2
  echo "$violations" >&2
  exit 1
fi

echo "check_layers: OK ($(find lib/features -path '*/domain/*' -name '*.dart' | wc -l | tr -d ' ') domain files checked)"
