#!/usr/bin/env bash
# QA 5.5 timed modifiability under load (P7-03 R2).
#
#   bash tests/qa55/run_qa55.sh [--api-mode | --auto-go]   (make qa55 ARGS="…")
#
# 1. checks the stack (smoke) and that civic + worker sign URLs for http://localhost:9000;
# 2. starts the observer (tests/qa55/observer.py): it signs in as Mona and Nour first;
# 3. then starts the QA 5.2 load in the background:
#      run-qa52.sh --rate 300 --duration 10m --no-faults --timeseries --evidence
#    with its evidence written to docs/m3/qa/qa55/load/ (QA52_EVIDENCE_DIR), not to qa52/;
# 4. the observer shows the protocol, counts down 60 s from the k6 start, and records GO when the
#    operator presses Enter (--api-mode: GO at the end of the countdown, the script is the manager;
#    --auto-go: GO at the end of the countdown, a Playwright-driven console does the steps);
# 5. waits for the load and the observer and prints the QA 5.5 verdict line.
#
# Run it right after `printf 'reset\n' | make reset && make smoke`. Nobody runs a docker compose
# command until the verdict line is printed. Env: CP_LAPTOP (evidence header, optional).
# The load log goes to tests/load/out/ (gitignored); evidence to docs/m3/qa/qa55/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

API_MODE=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --api-mode) API_MODE=(--api-mode); shift ;;
    --auto-go) API_MODE=(--auto-go); shift ;;
    -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

die() { echo "run_qa55: $*" >&2; exit 2; }
log() { echo "[$(date -u +%H:%M:%S)] $*"; }

EXPECTED_STORAGE="http://localhost:9000"
LOAD_EVIDENCE="docs/m3/qa/qa55/load"
OUT="tests/load/out"

for tool in docker uv k6; do command -v "$tool" >/dev/null 2>&1 || die "$tool not found"; done

log "stack health (smoke)"
bash infra/scripts/smoke.sh >/dev/null || die "stack is not healthy: run 'make smoke' and fix it first"

# A different signing endpoint breaks the report upload, and a different Compose value would make
# run-qa52.sh's final `up --no-deps worker` re-create the worker: a restart this run would count.
for service in civic worker; do
  running="$(docker compose exec -T "$service" sh -c 'printf "%s" "${STORAGE_PUBLIC_ENDPOINT:-}"' </dev/null 2>/dev/null | tr -d '\r')" ||
    die "cannot read the settings of the running $service"
  [[ "$running" == "$EXPECTED_STORAGE" ]] ||
    die "the running $service signs URLs for '$running', not $EXPECTED_STORAGE: start the stack with STORAGE_PUBLIC_ENDPOINT=$EXPECTED_STORAGE (DEMO_RUNBOOK.md section 5)"
done
configured="$(docker compose config --environment </dev/null 2>/dev/null | sed -n 's/^STORAGE_PUBLIC_ENDPOINT=//p' | tr -d '\r')"
[[ -z "$configured" || "$configured" == "$EXPECTED_STORAGE" ]] ||
  die "this shell or .env sets STORAGE_PUBLIC_ENDPOINT='$configured'; the stack runs with $EXPECTED_STORAGE (Compose would re-create the worker)"

mkdir -p "$OUT" "$LOAD_EVIDENCE"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
READY="$OUT/qa55-$STAMP-ready"
DONE="$OUT/qa55-$STAMP-load-done"
LOAD_LOG="$OUT/qa55-$STAMP-load.txt"
rm -f "$READY" "$DONE"

# The load waits for the observer's two logins (gateway: 10 logins/min/IP, k6 logs in once).
(
  for _ in $(seq 1 600); do [[ -f "$READY" ]] && break; sleep 0.5; done
  if [[ ! -f "$READY" ]]; then echo "observer not ready after 300 s" >"$LOAD_LOG"; echo 3 >"$DONE"; exit 3; fi
  rc=0
  QA52_EVIDENCE_DIR="$LOAD_EVIDENCE" SKIP_SMOKE=1 bash tests/load/run-qa52.sh --rate 300 --duration 10m \
    --no-faults --timeseries --evidence >"$LOAD_LOG" 2>&1 </dev/null || rc=$?
  echo "$rc" >"$DONE"
) &
LOAD_PID=$!

finish_load() {
  if kill -0 "$LOAD_PID" 2>/dev/null; then
    if [[ -f "$READY" ]]; then
      log "waiting for the QA 5.2 load to end (it restores the stack itself; do not stop it)"
      wait "$LOAD_PID" || true
    else
      kill "$LOAD_PID" 2>/dev/null || true
    fi
  fi
}
trap finish_load EXIT

log "QA 5.5 run qa55-$STAMP ${API_MODE[*]:-(human operator)}"
OBS_RC=0
uv run --project backend python tests/qa55/observer.py --stamp "$STAMP" --ready "$READY" \
  --load-done "$DONE" --load-dir "$LOAD_EVIDENCE" --laptop "${CP_LAPTOP:-}" "${API_MODE[@]}" || OBS_RC=$?

finish_load
LOAD_RC="$(cat "$DONE" 2>/dev/null || echo '?')"
log "load log: $LOAD_LOG (exit $LOAD_RC)"
grep -h '^QA 5.2:' "$LOAD_LOG" || log "no QA 5.2 verdict line in the load log"
exit "$OBS_RC"
