#!/bin/sh
# Offline: stage both examples into a temporary install and dry-run every brief they make. Also tests the example's
# hidden test (passes on the reference, fails on the original). Needs no Swarm.
set -u
repo=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/kit-examples-XXXXXX"); H=$T/home
export SWARM_WORKER_HOME=$H
sh "$repo/install.sh" >/dev/null
fails=0
ok() { if [ "$2" = 0 ]; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
out=$(sh "$repo/examples/coding-end-to-end/prep.sh" "$T/scratch" 2>&1); ok "coding example stages" $?
[ ! -e "$H/swarm-job/jobs/duration-parse-fix-coder-1/test_hidden_durations.py" ]; ok "hidden test kept out of the job folder" $?
! grep -rq hidden "$H/swarm-job/jobs/duration-parse-fix-coder-1/STEP.md"; ok "STEP.md does not mention the hidden test" $?
(cd "$H" && python3 -I -W ignore swarm-bridge/dispatch.py briefs/duration-parse-fix-coder-1.md --dry-run --agent swarm-coder --model thinker | grep -q "DRY RUN ok"); ok "coding brief passes the dry run" $?
sh "$repo/examples/coding-end-to-end/prep.sh" "$T/scratch" >/dev/null 2>&1; [ $? != 0 ]; ok "staging twice is refused (job ids are new every time)" $?
python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$H/queues/duration-demo.json"; ok "coding queue is valid JSON" $?
mkdir -p "$T/ref" && cp "$repo/examples/coding-end-to-end/hidden/reference_solution.py" "$T/ref/durations.py"
python3 -I "$T/scratch/test_hidden_durations.py" "$T/ref" >/dev/null; ok "hidden test passes on the reference" $?
python3 -I "$T/scratch/test_hidden_durations.py" "$T/scratch/before" >/dev/null; [ $? = 1 ]; ok "hidden test fails on the original" $?
(cd "$T/scratch/before" && cp "$repo/examples/coding-end-to-end/inputs/test_durations.py" . && python3 -I test_durations.py >/dev/null 2>&1); [ $? != 0 ]; ok "visible test fails on the original" $?
out=$(sh "$repo/examples/review-by-checklist/prep.sh" 2>&1); ok "review example stages" $?
[ "$(printf '%s\n' "$out" | grep -c 'DRY RUN ok')" = 2 ]; ok "both review briefs pass the dry run" $?
python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$H/queues/review-demo.json"; ok "review queue is valid JSON" $?
[ ! -e "$H/swarm-job/jobs/review-secrets-build-1/known_items.md" ]; ok "known items kept out of the job folder" $?
sed 's/<<TESTDB_PORT>>/5435/' "$repo/examples/coding-end-to-end/brief.md" | cmp -s - "$H/briefs/duration-parse-fix-coder-1.md"; ok "staged brief is the shipped brief with the configured port" $?
grep -q '<<' "$H/briefs/duration-parse-fix-coder-1.md"; [ $? = 1 ]; ok "no placeholder left in the staged brief" $?
rm -rf "$T"
[ $fails = 0 ] && echo "example tests: ALL PASS" || echo "example tests: $fails FAILED"
exit $([ $fails = 0 ] && echo 0 || echo 1)
