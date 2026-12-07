#!/usr/bin/env bash
# Stack smoke test: container health, gateway /healthz, one request per API prefix through the
# gateway (200 = service up, 503 problem+json = service not running), the web console with its
# security headers, JWKS, and the worker.
# Exit 1 if the gateway, the console, a security header or the worker is broken.
# SMOKE_STRICT=1 also fails when an API is not 200.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
GATEWAY_URL="${GATEWAY_URL:-http://localhost:8080}"
fail=0
broken=0
bad() { echo "  FAIL: $*" >&2; broken=1; }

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

jwks="$(curl -s -o /dev/null -w '%{http_code}' "$GATEWAY_URL/api/identity/.well-known/jwks.json")"
echo "GET /api/identity/.well-known/jwks.json -> $jwks"
case "$jwks" in
  200) ;;
  404) echo "  warning: no JWKS yet (added by P1-03)" ;;
  *) fail=1 ;;
esac

echo
echo "== web console"
html="$(curl -s "$GATEWAY_URL/")"
case "$html" in
  *'<div id="root">'*) echo "GET / -> console" ;;
  *) bad "GET / is not the web console" ;;
esac
asset="$(printf '%s' "$html" | grep -oE '/assets/[^"]+\.js' | head -n 1)"
[ -n "$asset" ] || bad "no hashed /assets/*.js in the console page"

# path, expected status, csp|nocsp. The CSP is console-only (P1-06 R4); the other three headers
# are on every response, /api/* included.
check_headers() {
  local head code h
  head="$(curl -s -D - -o /dev/null "$GATEWAY_URL$1" | tr -d '\r')"
  code="$(printf '%s\n' "$head" | awk 'NR == 1 { print $2 }')"
  echo "GET $1 -> $code"
  [ "$code" = "$2" ] || bad "$1: expected $2"
  for h in 'x-content-type-options: nosniff' 'x-frame-options: DENY' 'referrer-policy: no-referrer'; do
    printf '%s\n' "$head" | grep -iF "$h" >/dev/null || bad "$1: header missing: $h"
  done
  if [ "$3" = csp ]; then
    printf '%s\n' "$head" | grep -iF "content-security-policy: default-src 'self'" >/dev/null \
      || bad "$1: header missing: content-security-policy"
  elif printf '%s\n' "$head" | grep -i '^content-security-policy:' >/dev/null; then
    bad "$1: API response carries the console CSP"
  fi
  if printf '%s\n' "$head" | grep -iE '^access-control-allow-origin: *\*' >/dev/null; then
    bad "$1: sends Access-Control-Allow-Origin: *"
  fi
}
check_headers / 200 csp
[ -z "$asset" ] || check_headers "$asset" 200 csp
check_headers /civic 200 csp                  # deep link -> SPA fallback
check_headers /api/nope 404 nocsp             # nginx's own problem+json
check_headers /api/emergency/nope 404 nocsp   # proxied

# The console CSP img-src carries the storage origin, so presigned photos load (P3-04 R9).
# Expected value = what the running gateway got from compose (.env), not this shell.
storage_origin="$(docker compose exec -T gateway printenv STORAGE_PUBLIC_ENDPOINT 2>/dev/null | tr -d '\r')"
storage_origin="${storage_origin:-http://localhost:9000}"
storage_origin="${storage_origin%/}"
csp="$(curl -s -D - -o /dev/null "$GATEWAY_URL/" | tr -d '\r' | grep -i '^content-security-policy:')"
case "$csp" in
  *__STORAGE_ORIGIN__*) bad "CSP still has the __STORAGE_ORIGIN__ placeholder" ;;
  *"img-src "*"$storage_origin"*) echo "CSP img-src allows $storage_origin" ;;
  *) bad "CSP img-src does not allow $storage_origin" ;;
esac

echo
echo "== worker"
started="$(docker compose logs --no-log-prefix worker 2>/dev/null | grep 'worker started' | tail -n 1)"
if [ -n "$started" ]; then echo "$started"; else bad "worker logs contain no 'worker started'"; fi

if [ "$broken" -ne 0 ]; then
  echo "smoke: FAILED" >&2
  exit 1
fi
if [ "$fail" -ne 0 ] && [ "${SMOKE_STRICT:-0}" = "1" ]; then
  echo "smoke: FAILED (SMOKE_STRICT=1)" >&2
  exit 1
fi
echo
echo "smoke: done"
