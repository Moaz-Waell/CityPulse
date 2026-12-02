#!/usr/bin/env bash
# Restore dumps made by db-dump.sh. Usage:
#   bash infra/scripts/db-restore.sh infra/backups/<ts>-citypulse_db.dump   (one database)
#   bash infra/scripts/db-restore.sh infra/backups/<ts>                     (both databases)
# The target database is taken from the file name (identity_db / citypulse_db). The database
# is DROPPED and re-created from the dump (dumps are made with --create, so grants and per-DB
# role settings come back too). App containers are stopped during the restore and always
# started again afterwards, also when the restore fails.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
f="${1:-}"
[ -n "$f" ] || { echo "usage: $0 <file.dump | infra/backups/<timestamp>>" >&2; exit 2; }

files=()
if [[ "$f" == *.dump ]]; then
  files=("$f")
else
  for db in identity_db citypulse_db; do files+=("${f}-${db}.dump"); done
fi

db_of() {
  case "$(basename "$1")" in
    *identity_db.dump)  echo identity_db ;;
    *citypulse_db.dump) echo citypulse_db ;;
    *) return 1 ;;
  esac
}

for file in "${files[@]}"; do
  [ -s "$file" ] || { echo "not found or empty: $file" >&2; exit 1; }
  db_of "$file" >/dev/null || { echo "cannot tell the database from the name: $file" >&2; exit 1; }
done

apps=(identity civic emergency worker)
running=()
for s in "${apps[@]}"; do
  if [ -n "$(docker compose ps -q --status running "$s" 2>/dev/null)" ]; then running+=("$s"); fi
done
restart_apps() {
  if [ "${#running[@]}" -gt 0 ]; then docker compose start "${running[@]}" >/dev/null; fi
}
trap restart_apps EXIT
if [ "${#running[@]}" -gt 0 ]; then docker compose stop "${running[@]}" >/dev/null; fi

for file in "${files[@]}"; do
  db="$(db_of "$file")"
  echo "restoring $file -> $db (drop + re-create)"
  docker compose exec -T postgres psql -U postgres -d postgres -v ON_ERROR_STOP=1 -qtAc \
    "select pg_terminate_backend(pid) from pg_stat_activity where datname = '$db' and pid <> pg_backend_pid();" >/dev/null
  docker compose exec -T postgres pg_restore -U postgres -d postgres --clean --if-exists --create --exit-on-error < "$file"
done
echo "restore done"
