#!/bin/sh
# Guard of the live-stack test targets (P7-08): on the demo stack they would send real SMS and write
# test data. Asks the RUNNING worker, never .env. Exit 0: worker uses the console SMS provider in a
# local/test environment, or no worker runs (the target then works on a plain local stack).
# Exit 2, one line: anything else, also when Docker gives no clear answer.
set -u
cd "$(dirname "$0")/../.." || exit 2

refuse() {
  echo "refused: $* (see DEMO_RUNBOOK.md section 5)" >&2
  exit 2
}

worker="$(docker compose ps -q --status running worker 2>/dev/null)" ||
  refuse "cannot ask Docker whether a worker is running"
[ -n "$worker" ] || exit 0

settings="$(docker compose exec -T worker sh -c 'printf "%s|%s" "${SMS_PROVIDER:-}" "${APP_ENV:-}"' 2>/dev/null)" ||
  refuse "cannot read the settings of the running worker"
case "$settings" in
  'console|local' | 'console|test') ;;
  *) refuse "test targets run on a local stack only; the running worker has SMS_PROVIDER=${settings%%|*} APP_ENV=${settings#*|}" ;;
esac
