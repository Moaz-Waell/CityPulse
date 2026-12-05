#!/usr/bin/env bash
# Stack smoke test (R11): container health, gateway /healthz, and one request per API prefix
# through the gateway (200 = service up, 503 problem+json = service not running).
# Exit 1 if the gateway itself is down. SMOKE_STRICT=1 also fails when an API is not 200.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
GATEWAY_URL="${GATEWAY_URL:-http://localhost:8080}"
fail=0

echo "== containers"
printf '%-12s %-9s %-10s %s\n' SERVICE STATE HEALTH STATUS
docker compose ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.Status}}' |
  while IFS='|' read -r s st h stat; do
    printf '%-12s %-9s %-10s %s\n' "$s" "$st" "${h:--}" "$stat"
  done

echo
echo "== gateway"
code="$(curl -s -o /dev/null -w '%{http_code}' "$GATEWAY_URL/healthz")"
echo "GET /healthz -> $code"
[ "$code" = "200" ] || { echo "gateway is not healthy" >&2; exit 1; }

echo
echo "== services through the gateway"
for svc in identity civic emergency; do
  out="$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "$GATEWAY_URL/api/$svc/openapi.json")"
  echo "GET /api/$svc/openapi.json -> $out"
  case "$out" in 200*) ;; *) fail=1 ;; esac
done

if [ "$fail" -ne 0 ] && [ "${SMOKE_STRICT:-0}" = "1" ]; then
  echo "smoke: FAILED (SMOKE_STRICT=1)" >&2
  exit 1
fi
echo
echo "smoke: done"
