#!/bin/sh
# Throwaway Postgres for Swarm jobs, run by the controller (Swarm never runs shell scripts).
# Its own container, bound to 127.0.0.1 only, data in memory: never a role on a real database.
#   testdb.sh up                         start it (127.0.0.1:<testdb.port>, user swarm, no password)
#   testdb.sh status                     is it up, and which databases exist
#   testdb.sh new NAME [MIGRATIONS_DIR]  fresh database NAME (dropped first); migrated with sqlx-cli if a dir is given
#   testdb.sh drop NAME                  drop one database
#   testdb.sh sweep PREFIX               drop every database whose name starts with PREFIX (after each wave)
#   testdb.sh down                       stop it; every database in it is gone
# Port and image: "testdb" in kit.config.json (env SWARM_TESTDB_PORT overrides the port). Needs Docker with
# `docker compose`. psql: $SWARM_TESTDB_PSQL, else the one on PATH, else a usual libpq folder, else the container's.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
port=$(python3 -I "$here/kitconf.py" get testdb.port)
image=$(python3 -I "$here/kitconf.py" get testdb.image)
base="postgresql://swarm@127.0.0.1:$port"

dc() {
  command -v docker >/dev/null 2>&1 || { echo "docker not found: the test database needs Docker with 'docker compose'" >&2; exit 3; }
  SWARM_TESTDB_PORT=$port SWARM_TESTDB_IMAGE=$image docker compose -f "$here/testdb.compose.yml" "$@"
}
find_psql() {
  if [ -n "${SWARM_TESTDB_PSQL:-}" ]; then echo "$SWARM_TESTDB_PSQL"; return; fi
  if command -v psql >/dev/null 2>&1; then command -v psql; return; fi
  for d in ${SWARM_TESTDB_PSQL_DIRS-/opt/homebrew/opt/libpq/bin /usr/local/opt/libpq/bin /usr/lib/postgresql/17/bin /Applications/Postgres.app/Contents/Versions/latest/bin}; do
    if [ -x "$d/psql" ]; then echo "$d/psql"; return; fi
  done
}
PSQL=$(find_psql)
pq() {  # psql on the maintenance database "swarm"
  if [ -n "$PSQL" ]; then "$PSQL" "$base/swarm" "$@"
  else dc exec -T testdb psql -U swarm -d swarm "$@"; fi
}
name_ok() {  # $1 name, $2 minimum length
  case "$1" in ''|*[!a-z0-9_]*) echo "name must be lower-case letters, digits and _" >&2; exit 2;; esac
  [ ${#1} -ge "$2" ] || { echo "name must be at least $2 characters" >&2; exit 2; }
  case "$1" in swarm|postgres|template0|template1) echo "refused: $1 is the server's own database" >&2; exit 2;; esac
}

case "${1:-}" in
  up)
    dc up -d --wait
    pq -qtAc 'select 1' >/dev/null && echo "testdb up: $base" ;;
  status)
    dc ps --format '{{.Name}} {{.Status}}'
    pq -qtAc "select datname from pg_database where not datistemplate order by 1" ;;
  new)
    name_ok "${2:-}" 1
    pq -qc "DROP DATABASE IF EXISTS $2 WITH (FORCE)" -c "CREATE DATABASE $2"
    if [ -n "${3:-}" ]; then
      command -v sqlx >/dev/null 2>&1 || { echo "sqlx not found: migrate $base/$2 with your own tool" >&2; exit 3; }
      sqlx migrate run --source "$3" --database-url "$base/$2" >/dev/null
    fi
    echo "$base/$2" ;;
  drop)
    name_ok "${2:-}" 1
    pq -qc "DROP DATABASE IF EXISTS $2 WITH (FORCE)" ;;
  sweep)
    # Swarm may create databases, but its guard refuses DROP DATABASE: the controller sweeps after each wave.
    name_ok "${2:-}" 3
    for d in $(pq -qtAc "select datname from pg_database where not datistemplate and datname not in ('swarm', 'postgres') and left(datname, ${#2}) = '$2'"); do
      pq -qc "DROP DATABASE IF EXISTS $d WITH (FORCE)" && echo "dropped $d"
    done ;;
  down)
    dc down ;;
  *)
    sed -n '2,11p' "$0"; exit 2 ;;
esac
