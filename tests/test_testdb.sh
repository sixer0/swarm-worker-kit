#!/bin/sh
# Offline: testdb.sh against a fake docker and a fake psql that only record their arguments. No container starts.
set -u
repo=$(cd "$(dirname "$0")/.." && pwd)
T=$(cd "$(mktemp -d "${TMPDIR:-/tmp}/kit-testdb-XXXXXX")" && pwd)
B=$T/bin; H=$T/home; LOG=$T/calls.log
mkdir -p "$B" "$H/swarm-bridge"
cp "$repo/tools/testdb.sh" "$repo/tools/testdb.compose.yml" "$repo/tools/kitconf.py" "$H/swarm-bridge/"
fails=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; fails=$((fails + 1)); }
expect() { # expect NAME WANT_RC GOT_RC OUTPUT PATTERN
  if [ "$3" = "$2" ] && printf '%s' "$4" | grep -q -- "$5"; then pass "$1"; else fail "$1 (rc $3, want $2): $(printf '%s' "$4" | head -3)"; fi
}
logged() { grep -q -- "$2" "$LOG" && pass "$1" || fail "$1: $(cat "$LOG")"; }

cat > "$B/psql" <<'SH'
#!/bin/sh
echo "psql $*" >> "$FAKE_LOG"
case "$*" in *"select datname"*) for d in ${FAKE_DBS:-}; do echo "$d"; done;; esac
exit 0
SH
cat > "$B/docker" <<'SH'
#!/bin/sh
echo "docker port=$SWARM_TESTDB_PORT image=$SWARM_TESTDB_IMAGE $*" >> "$FAKE_LOG"
exit 0
SH
chmod +x "$B/psql" "$B/docker"
py=$(dirname "$(command -v python3)")
run() { : > "$LOG"; env -i HOME="$T" PATH="$B:$py:/usr/bin:/bin" FAKE_LOG="$LOG" SWARM_TESTDB_PSQL_DIRS= "$@" sh "$H/swarm-bridge/testdb.sh" $ARGS 2>&1; }

ARGS=""; out=$(run); expect "no command prints the usage" 2 $? "$out" "testdb.sh sweep PREFIX"
ARGS="new Bad-Name"; out=$(run); expect "a name with capitals or '-' is refused" 2 $? "$out" "lower-case letters"
ARGS="drop swarm"; out=$(run); expect "the server's own database is refused" 2 $? "$out" "server's own database"
ARGS="sweep jo"; out=$(run); expect "a sweep prefix under 3 characters is refused" 2 $? "$out" "at least 3"

ARGS="new job_a_1"; out=$(run); expect "new prints the DSN on the default port" 0 $? "$out" "^postgresql://swarm@127.0.0.1:5435/job_a_1$"
logged "new drops and creates on the maintenance database" "psql postgresql://swarm@127.0.0.1:5435/swarm -qc DROP DATABASE IF EXISTS job_a_1 WITH (FORCE) -c CREATE DATABASE job_a_1"

echo '{"testdb": {"port": 5599}}' > "$H/kit.config.json"
ARGS="new job_b_1"; out=$(run); expect "the port comes from kit.config.json" 0 $? "$out" "127.0.0.1:5599/job_b_1"
ARGS="new job_b_1"; out=$(run SWARM_TESTDB_PORT=5600); expect "SWARM_TESTDB_PORT overrides it" 0 $? "$out" "127.0.0.1:5600/job_b_1"
rm "$H/kit.config.json"

ARGS="up"; out=$(run); expect "up waits for the healthcheck" 0 $? "$out" "testdb up: postgresql://swarm@127.0.0.1:5435"
logged "up runs only this compose file, with port and image" "docker port=5435 image=pgvector/pgvector:pg17 compose -f $H/swarm-bridge/testdb.compose.yml up -d --wait"

ARGS="sweep job_a_"; out=$(run FAKE_DBS="job_a_1 job_a_2"); expect "sweep drops each listed database" 0 $? "$out" "dropped job_a_2"
logged "sweep matches by exact prefix, never the server's own" "left(datname, 6) = 'job_a_'"
logged "sweep leaves swarm and postgres out" "datname not in ('swarm', 'postgres')"

rm "$B/psql"
ARGS="drop job_c_1"; out=$(run); rc=$?; [ $rc = 0 ] && pass "drop without a host psql succeeds" || fail "drop without a host psql: rc $rc $out"
logged "container psql fallback" "compose -f $H/swarm-bridge/testdb.compose.yml exec -T testdb psql -U swarm -d swarm -qc DROP DATABASE IF EXISTS job_c_1"

C=$repo/tools/testdb.compose.yml
grep -q '"127.0.0.1:${SWARM_TESTDB_PORT' "$C" && pass "compose binds 127.0.0.1 only" || fail "compose port binding"
grep -q 'tmpfs:' "$C" && grep -q '/var/lib/postgresql/data' "$C" && pass "compose keeps data in memory" || fail "compose tmpfs"
grep -q 'restart: "no"' "$C" && pass "compose never restarts by itself" || fail "compose restart"
grep -qi 'password:' "$C" && fail "compose carries a password" || pass "compose carries no password"

cd / && rm -rf "$T"
[ $fails = 0 ] && echo "testdb tests: ALL PASS" || echo "testdb tests: $fails FAILED"
exit $([ $fails = 0 ] && echo 0 || echo 1)
