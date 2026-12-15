#!/bin/sh
# Stages a review-by-checklist wave: one build-profile job per checklist, on the worker tier, plus the queue.
# Run while no Swarm job is running. The sample project stands in for a real one; for a real project the human
# approves the file list first, and the copy leaves out build output, .git, .env and config files with secrets.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
H=${SWARM_WORKER_HOME:-$HOME/SwarmWorker}
[ -f "$H/swarm-bridge/brief_template.md" ] || { echo "no kit home at $H: run install.sh first"; exit 1; }
T=$(mktemp "${TMPDIR:-/tmp}/kit-template-XXXXXX")   # FORBIDDEN and REPORT come byte-identical from the template,
python3 -I "$H/swarm-bridge/kitconf.py" template > "$T"   # with the configured test database port filled in
mkdir -p "$H/queues"

make_review() {  # id goal checklist
  id=$1 goal=$2 checklist=$3
  J=$H/swarm-job/jobs/$id
  [ -e "$J" ] && { echo "exists: $J"; exit 1; }
  mkdir -p "$J"
  rsync -a --exclude .git --exclude .env --exclude __pycache__ --exclude .DS_Store "$here/sample-project/" "$J/project/"
  cp "$here/$checklist" "$J/CHECKLIST.md"
  {
    printf 'JOB: %s\n\n## GOAL\n%s\n\n' "$id" "$goal"
    printf '## INPUTS\n- jobs/%s/CHECKLIST.md\n- jobs/%s/project/feedbot/settings.py\n- jobs/%s/project/feedbot/fetch.py\n- jobs/%s/project/feedbot/store.py\n\n' "$id" "$id" "$id" "$id"
    printf '## ALLOWED PATHS\n- jobs/%s/THINKING.md\n- jobs/%s/FINDINGS.md\n\n' "$id" "$id"
    sed -n '/^## FORBIDDEN/,/^## SKILLS TO LOAD/p' "$T" | sed '$d'
    printf '## SKILLS TO LOAD\n- worker-deep-thinking\n- worker-refusals\n\n'
    printf '## STEPS\n'
    printf '1. Follow worker-deep-thinking: write a short Plan in jobs/%s/THINKING.md before your first edit, write each part'"'"'s result to disk as soon as it is done, add a Note only when the plan changes, and end with one Check of DONE MEANS.\n' "$id"
    printf '2. Read CHECKLIST.md fully. It names the questions, the files to read first and the verdict words to use.\n'
    printf '3. Read the code under jobs/%s/project. Do not run it: this is a reading job.\n' "$id"
    printf '4. Write jobs/%s/FINDINGS.md: one section per finding, in exactly this form:\n' "$id"
    printf '   ## F<n>: <short title>\n   - checklist item: <number from CHECKLIST.md>\n   - verdict: <one of the verdict words in CHECKLIST.md>\n   - where: <path relative to project>:<line>\n   - quote: `<the exact text of that line, copied, not retyped>`\n   - why: <one to three sentences>\n'
    printf '   Every checklist item gets at least one section, also when the answer is fine. A finding without an exact quote of a real line is not allowed.\n'
    printf '5. Write FINDINGS.md with one write call. Under CHECKS RUN give the number of files you read, the number of findings, and the number of write and edit calls you made.\n\n'
    printf '## DONE MEANS\n- jobs/%s/FINDINGS.md exists and every CHECKLIST.md item has at least one section with a verdict, a where and a quote.\n- Every quote is the exact text of the line it names.\n\n' "$id"
    sed -n '/^## REPORT/,$p' "$T"
  } > "$H/briefs/$id.md"
  echo "staged $id"
}

make_review review-secrets-build-1 \
  "Security review of the feedbot sample project against CHECKLIST.md (secrets and injection). Report findings with file:line and exact quotes; change no code." \
  checklist_secrets.md
make_review review-fetching-build-1 \
  "Review of the feedbot sample project against CHECKLIST.md (fetching behaviour and errors). Report findings with file:line and exact quotes; change no code." \
  checklist_fetching.md
cat > "$H/queues/review-demo.json" <<JSON
{"name": "review-demo", "width": 8, "load_max": 14.0, "closed": true,
 "jobs": [
  {"brief": "briefs/review-secrets-build-1.md", "agent": "build", "model": "worker", "project": "kit-examples",
   "task": "Security review: secrets and injection"},
  {"brief": "briefs/review-fetching-build-1.md", "agent": "build", "model": "worker", "project": "kit-examples",
   "task": "Review: fetching behaviour and errors"}
 ]}
JSON
echo "queue $H/queues/review-demo.json"
for id in review-secrets-build-1 review-fetching-build-1; do
  (cd "$H" && python3 -I -W ignore swarm-bridge/dispatch.py "briefs/$id.md" --dry-run | grep -m1 'DRY RUN')
done
rm -f "$T"
