#!/usr/bin/env bash
# Runs one integration-test flow N times on the emulator and records each run
# as evidence (P7-05). From frontend/mobile, stack up (except onboarding),
# after `make android-ports`:
#
#   bash integration_test/support/run_flows.sh civic_report_flow 3
#   bash integration_test/support/run_flows.sh sos_flow 3
#   bash integration_test/support/run_flows.sh onboarding_flow 3
#
# A failed run is recorded and reported, never retried.
set -u
flow="${1:?flow: civic_report_flow | sos_flow | onboarding_flow}"
runs="${2:-3}"
device="${DEVICE:-emulator-5554}"
cd "$(dirname "$0")/../.."
logs=build/integration_test_logs
mkdir -p "$logs"
failed=0
for i in $(seq 1 "$runs"); do
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  log="$logs/$flow-$stamp.log"
  if [ "$flow" = sos_flow ]; then
    adb -s "$device" emu geo fix 31.2357 30.0444 >/dev/null
    bash integration_test/support/grant_permissions.sh "$device" > "$logs/grant-$stamp.log" 2>&1 &
  fi
  flutter test "integration_test/$flow"_test.dart -d "$device" --dart-define-from-file=env/local.json > "$log" 2>&1
  code=$?
  wait
  echo "run $i/$runs ($stamp): exit $code"
  uv run python integration_test/support/collect_run.py "$log" "${flow%_flow}" "$stamp" "$code"
  [ "$code" -eq 0 ] || failed=$((failed + 1))
done
echo "$flow: $((runs - failed))/$runs passed"
[ "$failed" -eq 0 ]
