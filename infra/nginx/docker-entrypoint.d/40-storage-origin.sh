#!/bin/sh
# Puts the storage origin into the console CSP img-src (P3-04 R9), so presigned photo URLs load.
# Runs from the nginx image's /docker-entrypoint.sh before nginx starts (and once at image build).
# Source: the template with the inline-script hashes already filled in (render-csp.mjs, build
# time); __STORAGE_ORIGIN__ is replaced on every start, so a new STORAGE_PUBLIC_ENDPOINT only
# needs a restart, not a rebuild.
set -eu

ME=40-storage-origin.sh
TEMPLATE=${CSP_TEMPLATE:-/etc/nginx/csp/csp.conf.tmpl}
TARGET=${CSP_TARGET:-/etc/nginx/snippets/csp.conf}
ENDPOINT=${STORAGE_PUBLIC_ENDPOINT:-http://localhost:9000}

# Only a plain origin: scheme, host, optional port, optional single trailing slash.
# No path, query, fragment, userinfo or whitespace.
# grep matches line by line, so a value with a newline is rejected first.
if [ "$(printf '%s' "$ENDPOINT" | wc -l)" -ne 0 ] || ! printf '%s' "$ENDPOINT" | grep -Eq '^https?://[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[0-9]{1,5})?/?$'; then
  echo "$ME: STORAGE_PUBLIC_ENDPOINT must be a plain http(s)://host[:port] origin (no path, query or credentials); got '$ENDPOINT'" >&2
  exit 1
fi
ORIGIN=${ENDPOINT%/}

if [ ! -f "$TEMPLATE" ]; then
  echo "$ME: CSP template $TEMPLATE not found" >&2
  exit 1
fi
# `|` as the sed delimiter: the origin contains `/` and `:`, never `|` (checked above).
sed "s|__STORAGE_ORIGIN__|$ORIGIN|g" "$TEMPLATE" > "$TARGET"
echo "$ME: console CSP img-src and media-src allow $ORIGIN"
