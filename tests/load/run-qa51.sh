#!/usr/bin/env bash
# QA 5.1 run (P7-01 R5): SOS load + two console listeners + verdict (architecture §22.3).
#
#   bash tests/load/run-qa51.sh [--mode normal|busy] [--rate N] [--duration D] [--citizens N]
#
# normal (R1): 2 SOS/s for 3 min, 20 load citizens, nothing else running.
# busy   (R2): the same while run-qa52.sh sends 300 civic reports/min for 5 min (no faults). The
#              civic spike starts after the k6 logins, the SOS load about 30 s into it.
#
# Other env: CYCLE_S (2; seconds between an SOS and its cancel), BASE_URL, SEED_USER_PASSWORD,
# SKIP_SMOKE=1, BUSY_LEAD_S (36), CIVIC_DURATION (5m), QA51_EVIDENCE_DIR (docs/m3/qa/qa51).
# Works in Git Bash (Windows) and on Linux. Logs go to tests/load/out/ (gitignored), redacted.
# Local stacks only: load-citizens refuses APP_ENV=demo.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOAD="$ROOT/tests/load"
OUT="$LOAD/out"
cd "$ROOT"

MODE=normal
RATE=2
DURATION=3m
CITIZENS=20
CYCLE_S="${CYCLE_S:-2}"
BUSY_LEAD_S="${BUSY_LEAD_S:-36}"   # run-qa52.sh needs about 6 s before its first report
CIVIC_DURATION="${CIVIC_DURATION:-5m}"
export CP_BASE_URL="${BASE_URL:-http://localhost:8080}"

usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; }
die() { echo "run-qa51: $*" >&2; exit 2; }
log() { echo "[$(date -u +%H:%M:%S)] $*"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2 ;;
    --rate) RATE="$2"; shift 2 ;;
    --duration) DURATION="$2"; shift 2 ;;
    --citizens) CITIZENS="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done
case "$MODE" in normal) LABEL=R1 ;; busy) LABEL=R2 ;; *) die "--mode must be normal or busy" ;; esac
[[ "$RATE" =~ ^[1-9][0-9]*$ ]] || die "--rate must be a positive integer"
[[ "$CITIZENS" =~ ^[1-9][0-9]*$ ]] || die "--citizens must be a positive integer"
[[ "$DURATION" =~ ^([0-9]+[hms])+$ ]] || die "bad duration '$DURATION' (use e.g. 3m, 90s)"

# ---------------------------------------------------------------- preflight
command -v k6 >/dev/null 2>&1 || die "k6 not found (Windows: winget install k6 --source winget)"
command -v docker >/dev/null 2>&1 || die "docker not found"
command -v uv >/dev/null 2>&1 || die "uv not found"
K6_VERSION="$(k6 version | head -n 1 | awk '{print $2}')"
if [[ "${SKIP_SMOKE:-0}" != 1 ]]; then
  bash infra/scripts/smoke.sh >/dev/null || die "stack is not healthy: run 'make smoke' and fix it first"
fi

mkdir -p "$OUT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BASE="qa51-$STAMP-$LABEL"
ROWS="$OUT/$BASE-k6.jsonl"
CONSOLE="$OUT/$BASE-console.jsonl"
SUMMARY="$OUT/$BASE-k6-summary.json"
CIVIC_LOG="$OUT/$BASE-civic.txt"
STOP="$OUT/$BASE.stop"
exec > >(tee -a "$OUT/$BASE-run.txt") 2>&1

# Redact anything secret-looking before it reaches the terminal or the log file.
redact() { sed -E -u 's/(Bearer )[A-Za-z0-9._-]+/\1<redacted>/g; s/eyJ[A-Za-z0-9._-]+/<token>/g; s/(X-Amz-[A-Za-z-]+=)[^&" ]+/\1<redacted>/g; s/\+?20(1[0-9]{9})/<phone>/g'; }

LISTENER_PID=""; K6_PID=""; CIVIC_PID=""
cleanup() {
  touch "$STOP"
  for pid in $K6_PID $CIVIC_PID; do kill "$pid" 2>/dev/null || true; done
  [[ -z "$LISTENER_PID" ]] || wait "$LISTENER_PID" 2>/dev/null || true
  rm -f "$STOP"
}
trap cleanup EXIT

# wait_for FILE EVENT SECONDS PID: until FILE has the event line; fails if the process is gone.
wait_for() {
  local deadline=$((SECONDS + $3))
  until grep -q "\"event\": *\"$2\"" "$1" 2>/dev/null; do
    kill -0 "$4" 2>/dev/null || die "the process that should write '$2' has ended (see $BASE-run.txt)"
    (( SECONDS < deadline )) || die "no '$2' after $3 s"
    sleep 0.5
  done
}

log "QA 5.1 $LABEL ($MODE): ${RATE}/s for $DURATION, $CITIZENS citizens, cycle ${CYCLE_S} s, k6 $K6_VERSION"
docker compose exec -T ${SEED_USER_PASSWORD:+-e SEED_USER_PASSWORD} identity \
  python -m identity.cli load-citizens --count "$CITIZENS" | tr -d '\r'

uv run --project backend python tests/load/qa51_console.py --out "$CONSOLE" --stop-file "$STOP" 2>&1 | redact &
LISTENER_PID=$!
wait_for "$CONSOLE" ready 90 "$LISTENER_PID"
log "both consoles are open; k6 logs the citizens in (about $((CITIZENS * 13 / 2)) s)"

DELAY=0
[[ "$MODE" == normal ]] || DELAY="$BUSY_LEAD_S"
(
  cd "$LOAD"
  # Relative paths: k6 is a native Windows program and does not know /c/… paths.
  RATE="$RATE" DURATION="$DURATION" CITIZENS="$CITIZENS" CYCLE_S="$CYCLE_S" START_DELAY="${DELAY}s" \
    BASE_URL="$CP_BASE_URL" SUMMARY_PATH="out/$(basename "$SUMMARY")" \
    k6 run --quiet --log-format raw --console-output "out/$(basename "$ROWS")" qa-5-1-sos.js 2>&1 | redact
  exit "${PIPESTATUS[0]}"
) &
K6_PID=$!
wait_for "$ROWS" setup_done $((CITIZENS * 15 + 90)) "$K6_PID"

if [[ "$MODE" == busy ]]; then
  log "logins done; civic spike starts now, SOS load in ${DELAY} s"
  SKIP_SMOKE=1 bash tests/load/run-qa52.sh --rate 300 --duration "$CIVIC_DURATION" --no-faults >"$CIVIC_LOG" 2>&1 &
  CIVIC_PID=$!
else
  log "logins done; SOS load running"
fi

K6_EXIT=0
wait "$K6_PID" || K6_EXIT=$?
K6_PID=""
log "k6 finished (exit $K6_EXIT)"
sleep 5
touch "$STOP"
wait "$LISTENER_PID" || log "WARN the console listener failed"
LISTENER_PID=""

CIVIC_RC=0
SPIKE_ARGS=()
if [[ "$MODE" == busy ]]; then
  log "waiting for the civic run and its verifier"
  wait "$CIVIC_PID" || CIVIC_RC=$?
  CIVIC_PID=""
  CIVIC_LINE="$(grep '^QA 5.2: ' "$CIVIC_LOG" | tail -n 1 || true)"
  echo "${CIVIC_LINE:-QA 5.2: FAIL — no verdict line (see $(basename "$CIVIC_LOG"))}"
  SPIKE_ARGS=(--spike-summary tests/load/out/qa52-summary.json --spike-verdict "$(sed -n 's/^QA 5.2: \([A-Z]*\).*/\1/p' <<<"$CIVIC_LINE")")
fi

[[ -s "$SUMMARY" ]] || { echo "QA 5.1: FAIL — run=$LABEL, k6 wrote no summary (exit $K6_EXIT)"; exit 1; }
VERIFY_RC=0
uv run --project backend python tests/load/verify_qa51.py --rows "$ROWS" --console "$CONSOLE" \
  --k6-summary "$SUMMARY" --k6-exit "$K6_EXIT" --k6-version "$K6_VERSION" --label "$LABEL" \
  --mode "$MODE" --stamp "$STAMP" --rate "$RATE" --duration "$DURATION" --citizens "$CITIZENS" \
  --cycle "$CYCLE_S" "${SPIKE_ARGS[@]}" | tr -d '\r' || VERIFY_RC=$?
[[ "$VERIFY_RC" == 0 && "$CIVIC_RC" == 0 ]]
