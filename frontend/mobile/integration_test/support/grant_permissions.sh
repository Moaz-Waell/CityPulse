#!/usr/bin/env bash
# Grants the app's runtime permissions as soon as `flutter test` has installed
# it. `flutter test` installs a fresh app for every run, and a test cannot
# answer Android's system permission dialogs. Start this just before the
# test (in the background or a second terminal):
#
#   bash integration_test/support/grant_permissions.sh emulator-5554 &
#
# Exits 0 once granted, 1 if the app did not appear within 5 minutes.
set -u
serial="${1:-emulator-5554}"
pkg=com.citypulse
for _ in $(seq 1 600); do
  if adb -s "$serial" shell pm list packages 2>/dev/null | tr -d '\r' | grep -qx "package:$pkg"; then
    for p in ACCESS_FINE_LOCATION ACCESS_COARSE_LOCATION POST_NOTIFICATIONS RECORD_AUDIO; do
      adb -s "$serial" shell pm grant "$pkg" "android.permission.$p" 2>/dev/null || true
    done
    echo "grant_permissions: granted on $serial"
    exit 0
  fi
  sleep 0.5
done
echo "grant_permissions: $pkg was not installed on $serial within 5 minutes" >&2
exit 1
