#!/usr/bin/env bash
# Forward the gateway (8080) and MinIO (9000) to the emulator / USB phone, so the app uses
# http://localhost:8080 and http://localhost:9000 on every device. Re-run after each emulator restart.
set -euo pipefail
command -v adb >/dev/null 2>&1 || { echo "adb not found (Android SDK platform-tools)" >&2; exit 1; }
adb reverse tcp:8080 tcp:8080
adb reverse tcp:9000 tcp:9000
adb reverse --list
