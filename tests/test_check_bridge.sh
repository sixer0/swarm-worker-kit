#!/bin/sh
# Runs the real monitor (bridge.py) from a temporary install against a stub job server, then check_bridge.sh.
# Needs permission to listen on 127.0.0.1 (some agent sandboxes block it: run from an ordinary terminal).
set -u
repo=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/kit-bridge-XXXXXX"); H=$T/home
SWARM_WORKER_HOME=$H sh "$repo/install.sh" >/dev/null
umask 077; python3 -c 'import secrets; print(secrets.token_hex(24))' > "$H/swarm-bridge/.password"
ports=$(python3 -c 'import socket
s=[socket.socket() for _ in range(2)]
[x.bind(("127.0.0.1",0)) for x in s]; print(" ".join(str(x.getsockname()[1]) for x in s))')
SP=${ports% *}; MP=${ports#* }
export SWARM_SERVER_PORT=$SP SWARM_MONITOR_PORT=$MP
python3 -I "$repo/tests/fake_swarm.py" "$SP" "$H/swarm-bridge/.password" opencode & f=$!
python3 -I -W ignore "$H/swarm-bridge/bridge.py" > "$T/bridge.log" 2>&1 & b=$!
i=0; until curl --noproxy '*' -s -o /dev/null "http://127.0.0.1:$MP/api/state" || [ $i -ge 50 ]; do sleep 0.2; i=$((i + 1)); done
sh "$H/swarm-bridge/check_bridge.sh"; rc=$?
kill $b $f 2>/dev/null; wait $b $f 2>/dev/null
[ $rc = 0 ] || { echo "bridge log:"; cat "$T/bridge.log"; }
rm -rf "$T"
[ $rc = 0 ] && echo "monitor tests: ALL PASS" || echo "monitor tests: FAILED"
exit $rc
