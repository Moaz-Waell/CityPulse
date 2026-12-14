#!/usr/bin/env bash
# Fault-injection runs (P6-05 R3, architecture.md §21.4). `make resilience` calls this.
#
#   bash tests/resilience/run_resilience.sh [--no-reset] [f1 f2 f3 f4]
#
# f1 worker SIGKILL during 50 reports     f2 PostgreSQL paused 20 s during 10 SOS
# f3 Redis stopped for 5 s                f4 poison civic.intake entry -> DLQ -> replay -> DLQ
#
# It first DELETES all local data (infra/scripts/reset.sh, which asks) unless --no-reset is given.
# This script injects the faults with `docker compose`; checks.py drives the load through the
# gateway and measures. They signal each other with empty files in a temporary folder.
# Evidence: docs/m3/qa/resilience/results.md + one raw JSON file per scenario and run. A failing
# scenario does not stop the next ones; the exit code is 1 if any failed.
# About 20 min: f4 waits twice for 5 deliveries, 60-90 s apart.
# Env: CP_BASE_URL, CP_STORAGE_URL, SEED_USER_PASSWORD, OUT_DIR.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
export CP_BASE_URL="${CP_BASE_URL:-http://localhost:8080}"
export CP_STORAGE_URL="${CP_STORAGE_URL:-http://localhost:9000}"
STREAM=civic.intake

RESET=1
SCENARIOS=()
for arg in "$@"; do
  case "$arg" in
    --no-reset) RESET=0 ;;
    f1|f2|f3|f4) SCENARIOS+=("$arg") ;;
    -h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown argument: $arg (see --help)" >&2; exit 2 ;;
  esac
done
[[ ${#SCENARIOS[@]} -gt 0 ]] || SCENARIOS=(f1 f2 f3 f4)

log() { echo "[$(date -u +%H:%M:%S)] $*"; }
die() { echo "resilience: $*" >&2; exit 2; }
checks() { (cd backend && exec uv run python ../tests/resilience/checks.py "$@"); }
# --no-deps: starting the worker must not re-run the one-shot migrate/seed jobs it depends on.
start_worker() { docker compose up -d --no-deps worker >/dev/null 2>&1; }

SYNC="$(mktemp -d)"
PID=""
restore() {  # never leave the stack broken, whatever happened to this script
  docker compose unpause postgres >/dev/null 2>&1 || true
  docker compose up -d --no-deps redis >/dev/null 2>&1 || true
  start_worker || true
  [[ -z "$PID" ]] || kill "$PID" 2>/dev/null || true
  rm -rf "$SYNC"
}

# wait_for <file> <seconds>: until checks.py (PID) creates the file. Fails if it ends or hangs.
wait_for() {
  local deadline=$((SECONDS + $2))
  until [[ -e "$SYNC/$1" ]]; do
    kill -0 "$PID" 2>/dev/null || { log "checks.py ended before $1"; return 1; }
    (( SECONDS < deadline )) || { log "no $1 after $2 s"; return 1; }
    sleep 0.1
  done
}
signal() { : >"$SYNC/$1"; }
start_checks() { checks "$1" --sync "$SYNC" </dev/null & PID=$!; }
finish_checks() { local rc=0; wait "$PID" || rc=$?; PID=""; return "$rc"; }

wait_worker() {
  local _
  for _ in $(seq 60); do
    [[ "$(docker compose ps worker --format '{{.Health}}' | tr -d '\r')" == healthy ]] && return 0
    sleep 2
  done
  die "the worker is not healthy"
}

run_f1() {
  start_checks f1
  if wait_for f1.kill 300; then
    log "F1 FAULT: SIGKILL worker"
    docker compose kill -s SIGKILL worker >/dev/null 2>&1 || log "WARN kill failed"
    sleep 10
    log "F1 FAULT: start worker again"
    start_worker || log "WARN worker start failed"
    signal f1.restarted
  fi
  finish_checks
}

run_f2() {
  start_checks f2
  if wait_for f2.ready 120; then
    log "F2 FAULT: pause postgres for 20 s"
    docker compose pause postgres >/dev/null 2>&1 || log "WARN pause failed"
    signal f2.paused
    sleep 20
    signal f2.unpausing
    docker compose unpause postgres >/dev/null 2>&1 || log "WARN unpause failed"
    signal f2.unpaused
    log "F2 FAULT: postgres unpaused"
  fi
  finish_checks
}

run_f3() {
  start_checks f3
  if wait_for f3.ready 120; then
    sleep 1   # a few probes against a healthy Redis first
    # 5 s, not a restart: its gap (0.6-1 s) is shorter than civic's one retry (2 s timeout), so a
    # 503 only appeared by chance (P7-02).
    signal f3.stopping
    log "F3 FAULT: stop redis"
    docker compose stop redis >/dev/null 2>&1 || log "WARN stop failed"
    signal f3.stopped
    sleep 5
    signal f3.starting
    log "F3 FAULT: start redis"
    docker compose start redis >/dev/null 2>&1 || log "WARN start failed"
    signal f3.started
    log "F3 FAULT: redis started"
  fi
  finish_checks
}

run_f4() {
  local id
  checks f4-plant --sync "$SYNC" </dev/null || return 1
  id="$(tr -d '\r\n' <"$SYNC/f4.dlq_id")"
  log "F4: make dlq-list s=$STREAM"
  make --no-print-directory dlq-list s="$STREAM" </dev/null | tee "$SYNC/f4.list"
  log "F4: make dlq-replay s=$STREAM id=$id"
  make --no-print-directory dlq-replay s="$STREAM" id="$id" </dev/null | tee "$SYNC/f4.replay"
  checks f4-replayed --sync "$SYNC" </dev/null
}

# ---------------------------------------------------------------- main
if [[ "$RESET" == 1 ]]; then
  bash infra/scripts/reset.sh   # asks; "aborted" ends the run here
fi
trap restore EXIT
checks ready
wait_worker
log "stack ready; scenarios: ${SCENARIOS[*]}"

FAILED=0
for scenario in "${SCENARIOS[@]}"; do
  log "=== ${scenario^^}"
  "run_$scenario" || { log "${scenario^^} FAILED"; FAILED=1; }
  docker compose unpause postgres >/dev/null 2>&1 || true
  start_worker || die "could not start the worker again"
  wait_worker
done
checks report
if [[ "$FAILED" == 0 ]]; then
  log "resilience: all passed"
else
  log "resilience: FAILED (see docs/m3/qa/resilience/results.md)"
fi
exit "$FAILED"
