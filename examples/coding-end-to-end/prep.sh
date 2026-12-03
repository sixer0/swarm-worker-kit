#!/bin/sh
# Stages the example job in the kit home: job folder, brief, queue. Never copies hidden/ there.
# Run while no Swarm job is running. Usage: sh prep.sh [SCRATCH_DIR for the hidden test]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
H=${SWARM_WORKER_HOME:-$HOME/SwarmWorker}
id=duration-parse-fix-coder-1
J=$H/swarm-job/jobs/$id
[ -d "$H/swarm-bridge" ] || { echo "no kit home at $H: run install.sh first"; exit 1; }
[ -e "$J" ] && { echo "exists: $J (job ids are new every time; delete nothing, pick a new id)"; exit 1; }
mkdir -p "$J" "$H/queues"
cp "$here/STEP.md" "$here/inputs/durations.py" "$here/inputs/test_durations.py" "$J/"
port=$(python3 -I "$H/swarm-bridge/kitconf.py" get testdb.port)   # FORBIDDEN carries the configured port
sed "s/<<TESTDB_PORT>>/$port/" "$here/brief.md" > "$H/briefs/$id.md"
cp "$here/queue.json" "$H/queues/duration-demo.json"
S=${1:-${TMPDIR:-/tmp}/kit-scratch-$id}
mkdir -p "$S/before"
cp "$here/hidden/test_hidden_durations.py" "$S/"
cp "$here/inputs/durations.py" "$S/before/"
echo "staged $J"
echo "brief   $H/briefs/$id.md"
echo "queue   $H/queues/duration-demo.json"
echo "hidden  $S/test_hidden_durations.py sha256 $(shasum -a 256 "$S/test_hidden_durations.py" | cut -d' ' -f1)"
echo "next: cd $H && python3 -I -W ignore swarm-bridge/dispatch.py briefs/$id.md --dry-run"
