#!/bin/sh
# collect.sh <job id> <evidence folder> [OUT_DIR]: copy a job's output out of swarm-job without entering it.
set -u
H=${SWARM_WORKER_HOME:-$HOME/SwarmWorker}
id=$1; ev=$2; O=${3:-${TMPDIR:-/tmp}/kit-review-demo}/$id
J=$H/swarm-job/jobs/$id
mkdir -p "$O"
[ -f "$J/FINDINGS.md" ] && cp "$J/FINDINGS.md" "$O/"
for f in report.md changes.txt run.json; do [ -f "$ev/$f" ] && cp "$ev/$f" "$O/"; done
echo "-- not ALLOWED:"; sed '/^-- path watch/q' "$O/changes.txt" 2>/dev/null | grep -v -E '^(ALLOWED|OTHER-JOB|SWARM-OWN|-- path watch)' || echo none
python3 -I -c "import json,sys;d=json.load(open(sys.argv[1]));print('tools',d.get('tool_calls'),'status',d.get('status'))" "$O/run.json" 2>/dev/null
head -1 "$O/report.md" 2>/dev/null; ls "$O"
echo "next: one background verifier with controller/verify_review_prompt.md, {FINDINGS}=$O/FINDINGS.md, {OUT}=$O/VERIFY.md"
