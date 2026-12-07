#!/usr/bin/env bash
# QA 5.2 run (P3-05 R4): k6 civic spike + fault injection + 0-lost verifier.
#
#   bash tests/load/run-qa52.sh [--rate N] [--duration 5m] [--no-faults] [--faults K,S,P,U]
#
# Faults (seconds after k6 starts; env FAULT_KILL_AT / FAULT_START_AT / FAULT_PAUSE_AT /
# FAULT_UNPAUSE_AT or --faults): SIGKILL the worker, start it again, pause PostgreSQL, unpause it.
# Defaults 60,90,150,170 fit the 5-minute evidence run (P7-02). Every fault must happen before
# the run ends, so a 2-minute dry run needs a shorter timeline, e.g. --faults 20,40,70,90.
#
# Other env: BASE_URL, SEED_USER_PASSWORD, DRAIN_TIMEOUT_S (600), SKIP_SMOKE=1.
# Works in Git Bash (Windows) and on Linux. Output goes to tests/load/out/ (gitignored); tokens,
# presigned URLs and phone numbers are redacted from the k6 log.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOAD="$ROOT/tests/load"
OUT="$LOAD/out"
cd "$ROOT"

RATE="${SPIKE_RATE:-300}"
DURATION="${DURATION:-5m}"
FAULTS=1
KILL_AT="${FAULT_KILL_AT:-60}"
START_AT="${FAULT_START_AT:-90}"
PAUSE_AT="${FAULT_PAUSE_AT:-150}"
UNPAUSE_AT="${FAULT_UNPAUSE_AT:-170}"

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --rate) RATE="$2"; shift 2 ;;
    --duration) DURATION="$2"; shift 2 ;;
    --no-faults) FAULTS=0; shift ;;
    --faults) IFS=, read -r KILL_AT START_AT PAUSE_AT UNPAUSE_AT <<<"$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

die() { echo "run-qa52: $*" >&2; exit 2; }
log() { echo "[$(date -u +%H:%M:%S)] $*"; }

# "2m", "90s", "1m30s", "1h" -> seconds
to_seconds() {
  local text="$1" total=0 n unit
  [[ "$text" =~ ^([0-9]+[hms])+$ ]] || die "bad duration '$text' (use e.g. 2m, 90s, 1m30s)"
  while [[ "$text" =~ ^([0-9]+)([hms])(.*)$ ]]; do
    n="${BASH_REMATCH[1]}"; unit="${BASH_REMATCH[2]}"; text="${BASH_REMATCH[3]}"
    case "$unit" in h) total=$((total + n * 3600)) ;; m) total=$((total + n * 60)) ;; s) total=$((total + n)) ;; esac
  done
  echo "$total"
}

[[ "$RATE" =~ ^[0-9]+$ && "$RATE" -gt 0 ]] || die "--rate must be a positive integer"
DURATION_S="$(to_seconds "$DURATION")"

if [[ "$FAULTS" == 1 ]]; then
  for t in "$KILL_AT" "$START_AT" "$PAUSE_AT" "$UNPAUSE_AT"; do
    [[ "$t" =~ ^[0-9]+$ ]] || die "fault times must be whole seconds (got '$t')"
    (( t < DURATION_S )) || die "fault at +${t}s is not before the end of the run (${DURATION_S}s): use --faults K,S,P,U (e.g. 20,40,70,90 for 2m) or a longer --duration"
  done
  (( KILL_AT < START_AT && PAUSE_AT < UNPAUSE_AT )) || die "need kill < start and pause < unpause"
fi

# ---------------------------------------------------------------- preflight
command -v k6 >/dev/null 2>&1 || die "k6 not found (Windows: winget install k6 --source winget; Linux: https://grafana.com/docs/k6/latest/set-up/install-k6/)"
command -v docker >/dev/null 2>&1 || die "docker not found"
log "k6: $(k6 version | head -n 1)"
if [[ "${SKIP_SMOKE:-0}" != 1 ]]; then
  log "stack health (smoke)"
  bash infra/scripts/smoke.sh >/dev/null || die "stack is not healthy: run 'make smoke' and fix it first"
fi

mkdir -p "$OUT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
MODE_TAG=$([[ "$FAULTS" == 1 ]] && echo faults || echo nofaults)
K6_LOG="$OUT/qa52-$STAMP-$MODE_TAG-k6.txt"
VERIFY_LOG="$OUT/qa52-$STAMP-$MODE_TAG-verify.txt"
RUN_LOG="$OUT/qa52-$STAMP-$MODE_TAG-run.txt"
SUMMARY="$OUT/qa52-summary.json"
rm -f "$SUMMARY"
exec > >(tee -a "$RUN_LOG") 2>&1   # the whole run, fault timeline included

verifier() { docker compose exec -T "$@" worker python - <"$LOAD/verify_qa52.py"; }

DLQ_START="$(verifier -e MODE=baseline | tr -d '\r' | sed -n 's/^DLQ_LEN=//p')"
[[ "$DLQ_START" =~ ^[0-9]+$ ]] || die "could not read XLEN civic.intake.dlq"
log "baseline: civic.intake.dlq length $DLQ_START"

# Pad the receipt window by 5 s: the Docker VM clock can lag the host clock a little.
RUN_START="$(date -u -d '-5 seconds' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u +%Y-%m-%dT%H:%M:%SZ)"
log "QA 5.2 start: ${RATE}/min for ${DURATION} ($([[ "$FAULTS" == 1 ]] && echo "faults +${KILL_AT}/+${START_AT}/+${PAUSE_AT}/+${UNPAUSE_AT} s" || echo "no faults"))"

# Redact anything secret-looking before it reaches the terminal or the log file.
redact() { sed -E -u 's/(Bearer )[A-Za-z0-9._-]+/\1<redacted>/g; s/(X-Amz-[A-Za-z-]+=)[^&" ]+/\1<redacted>/g; s/https?:\/\/[^" ]*\?[^" ]*/<url-redacted>/g; s/\+?20(1[0-9]{9})/<phone>/g'; }

(
  cd "$LOAD"
  SPIKE_RATE="$RATE" DURATION="$DURATION" SUMMARY_PATH="out/qa52-summary.json" \
    k6 run --quiet qa-5-2-civic-spike.js 2>&1 | redact | tee "$K6_LOG"
  exit "${PIPESTATUS[0]}"
) &
K6_PID=$!

# `up --no-deps` starts only the worker container: `start worker` would re-run the one-shot
# migrate/seed jobs it depends on and add their time to the outage.
start_worker() { docker compose up -d --no-deps worker >/dev/null 2>&1; }
restore() {
  # Never leave the stack broken, whatever happened to this script.
  docker compose unpause postgres >/dev/null 2>&1 || true
  start_worker || true
}
trap restore EXIT

if [[ "$FAULTS" == 1 ]]; then
  T0=$SECONDS
  at() { local wait=$(( $1 - (SECONDS - T0) )); (( wait > 0 )) && sleep "$wait"; return 0; }
  at "$KILL_AT";    log "FAULT +${KILL_AT}s: SIGKILL worker";     docker compose kill -s KILL worker >/dev/null 2>&1 || log "WARN kill failed"
  at "$START_AT";   log "FAULT +${START_AT}s: start worker";      start_worker || log "WARN worker start failed"
  at "$PAUSE_AT";   log "FAULT +${PAUSE_AT}s: pause postgres";    docker compose pause postgres >/dev/null 2>&1 || log "WARN pause failed"
  at "$UNPAUSE_AT"; log "FAULT +${UNPAUSE_AT}s: unpause postgres"; docker compose unpause postgres >/dev/null 2>&1 || log "WARN unpause failed"
fi

K6_RC=0
wait "$K6_PID" || K6_RC=$?
K6_END="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
RUN_END="$(date -u -d '+5 seconds' +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || date -u +%Y-%m-%dT%H:%M:%SZ)"
log "k6 finished (exit $K6_RC)"
restore

[[ -s "$SUMMARY" ]] || { echo "QA 5.2: FAIL — k6 wrote no summary (exit $K6_RC)"; exit 1; }
json_num() { tr -d '\r\n ' <"$SUMMARY" | grep -o "\"$1\":[^,}]*" | head -n 1 | cut -d: -f2- | tr -d '"'; }
EXPECTED_202="$(json_num intake_202)"
REPORTER_ID="$(json_num reporter_id)"
AVAILABILITY="$(json_num availability_pct)"
STEP_FAILED="$(json_num step_failed)"
[[ "$EXPECTED_202" =~ ^[0-9]+$ ]] || die "intake_202 missing from the k6 summary"
[[ "$REPORTER_ID" =~ ^[0-9a-f-]{36}$ ]] || die "reporter_id missing from the k6 summary"

log "verifier (drain timeout ${DRAIN_TIMEOUT_S:-600} s)"
VERIFY_RC=0
verifier -e RUN_START="$RUN_START" -e RUN_END="$RUN_END" -e EXPECTED_202="$EXPECTED_202" \
  -e REPORTER_ID="$REPORTER_ID" -e DLQ_START="$DLQ_START" -e K6_END="$K6_END" -e DRAIN_TIMEOUT_S="${DRAIN_TIMEOUT_S:-600}" \
  2>&1 | tr -d '\r' | redact | tee "$VERIFY_LOG" || VERIFY_RC=$?   # pipefail: the verifier's code

LINE="$(grep '^VERIFY ' "$VERIFY_LOG" | tail -n 1 || true)"
field() { sed -n "s/.* $1=\([^ ]*\).*/\1/p" <<<"$LINE"; }
if [[ "$K6_RC" == 0 && "$VERIFY_RC" == 0 && -n "$LINE" ]]; then VERDICT=PASS; else VERDICT=FAIL; fi
FINAL_LINE="QA 5.2: $VERDICT — sent=$(field sent) final=$(field final) lost=$(field lost) extra=$(field extra) failed=$(field failed) queued_left=$(field queued_left) dup_tickets=$(field dup_tickets) step_failed=${STEP_FAILED} availability=${AVAILABILITY}% drain_s=$(field drain_s) (k6 exit $K6_RC, verifier exit $VERIFY_RC)"
echo "$FINAL_LINE" | tee -a "$VERIFY_LOG"
cp "$SUMMARY" "$OUT/qa52-$STAMP-$MODE_TAG-summary.json"
log "logs: $(basename "$RUN_LOG"), $(basename "$K6_LOG"), $(basename "$VERIFY_LOG") in tests/load/out/"
[[ "$VERDICT" == PASS ]]
