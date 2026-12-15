#!/bin/sh
# Guard of the live-stack test targets (P7-08): on the demo stack they would send real SMS and write
# test data. Asks the RUNNING worker, never .env. Exit 0: the worker uses the console SMS provider
# in a local/test environment, or no CityPulse service runs at all (nothing can be sent).
# Exit 2, one line: anything else. Services without a worker count as unsafe: a demo stack whose
# worker crashed would keep a requested code in Redis and send it when the worker is back.
set -u
exec </dev/null   # docker compose exec would eat the answer piped to a target
cd "$(dirname "$0")/../.." || exit 2

refuse() {
  echo "refused: $* (see DEMO_RUNBOOK.md section 5)" >&2
  exit 2
}

active="$(docker compose ps --format '{{.Service}}' 2>/dev/null)" ||  # not the stopped ones
  refuse "cannot ask Docker which services are running"
[ -n "$active" ] || exit 0

worker="$(docker compose ps -q --status running worker 2>/dev/null)" ||
  refuse "cannot ask Docker whether the worker is running"
[ -n "$worker" ] || refuse "the stack is up but its worker is not running; on a local stack run 'make up' first"

settings="$(docker compose exec -T worker sh -c 'printf "%s|%s" "${SMS_PROVIDER:-}" "${APP_ENV:-}"' 2>/dev/null)" ||
  refuse "cannot read the settings of the running worker"
case "$settings" in
  'console|local' | 'console|test') ;;
  *) refuse "test targets run on a local stack only; the running worker has SMS_PROVIDER=${settings%%|*} APP_ENV=${settings#*|}" ;;
esac
