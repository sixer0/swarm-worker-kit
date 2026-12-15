#!/bin/sh
# Offline: install into a temporary SWARM_WORKER_HOME, check what install.sh must keep, and run dispatch.py --dry-run
# from that install against a sample brief, plus the briefs and options it must refuse. Needs no Swarm.
set -u
repo=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/kit-install-XXXXXX")
H=$T/home
fails=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; fails=$((fails + 1)); }
expect() { # expect NAME WANT_RC GOT_RC OUTPUT PATTERN
  if [ "$3" = "$2" ] && printf '%s' "$4" | grep -q -- "$5"; then pass "$1"; else fail "$1 (rc $3, want $2): $(printf '%s' "$4" | head -3)"; fi
}

out=$(SWARM_WORKER_HOME=$H sh "$repo/install.sh" 2>&1); rc=$?
expect "install into a temp home" 0 $rc "$out" "installed in $H"
for f in swarm-bridge/dispatch.py swarm-bridge/pipeline.py swarm-bridge/bridge.py swarm-bridge/kitconf.py \
         swarm-bridge/brief_template.md swarm-bridge/testdb.sh swarm-bridge/testdb.compose.yml swarm-job/SWARM.md swarm-job/.agents/skills/worker-coding/SKILL.md \
         swarm-job/.agents/skills/worker-refusals/SKILL.md kit.config.json projects.json; do
  [ -f "$H/$f" ] && pass "installed $f" || fail "missing $f"
done
[ -e "$H/swarm-bridge/.password" ] && fail "install created a .password" || pass "no .password created"
py=$(python3 -I "$H/swarm-bridge/kitconf.py" home); [ "$(cd "$py" && pwd -P)" = "$(cd "$H" && pwd -P)" ] && pass "installed tools find their home" || fail "kitconf home: $py"

# A second install keeps what is the user's.
mkdir -p "$H/evidence/old-job-1/20260101T000000Z" "$H/swarm-job/jobs/old-job-1"
echo keep > "$H/evidence/old-job-1/20260101T000000Z/report.md"; echo keep > "$H/swarm-job/jobs/old-job-1/out.txt"
echo not-a-real-secret > "$H/swarm-bridge/.password"; echo '{"models":{"thinker":"x/edited"}}' > "$H/kit.config.json"
echo '{"rules": [["*", "mine"]]}' > "$H/projects.json"; echo keep > "$H/briefs/old-job-1.md"
SWARM_WORKER_HOME=$H sh "$repo/install.sh" >/dev/null 2>&1
for f in evidence/old-job-1/20260101T000000Z/report.md swarm-job/jobs/old-job-1/out.txt briefs/old-job-1.md; do
  [ "$(cat "$H/$f")" = keep ] && pass "reinstall kept $f" || fail "reinstall changed $f"
done
[ "$(cat "$H/swarm-bridge/.password")" = not-a-real-secret ] && pass "reinstall kept .password" || fail "reinstall changed .password"
grep -q x/edited "$H/kit.config.json" && pass "reinstall kept kit.config.json" || fail "reinstall replaced kit.config.json"
grep -q mine "$H/projects.json" && pass "reinstall kept projects.json" || fail "reinstall replaced projects.json"
rm "$H/swarm-bridge/.password"; cp "$repo/kit.config.example.json" "$H/kit.config.json"

# dispatch.py --dry-run from the install, against the sample brief.
cd "$H"
cp swarm-bridge/brief_example.md briefs/sort-fruit-01.md
D="python3 -I -W ignore swarm-bridge/dispatch.py"
out=$($D briefs/sort-fruit-01.md --dry-run 2>&1); rc=$?
expect "dry run of the sample brief" 0 $rc "$out" "DRY RUN ok, server not contacted"
expect "dry run lists the allowed file" 0 $rc "$out" 'jobs/sort-fruit-01/sorted.txt'
out=$($D briefs/sort-fruit-01.md --dry-run --agent swarm-coder --model thinker --task "Sort the fruit list" 2>&1); rc=$?
expect "tier name maps to the configured model id" 0 $rc "$out" '"-m", "my-provider/thinker"'
expect "session title carries task, profile and job id" 0 $rc "$out" 'Sort the fruit list .u00b7 Swarm Coder .sort-fruit-01.'
out=$($D briefs/sort-fruit-01.md --dry-run --model my-provider/worker 2>&1); rc=$?
expect "a configured full id is accepted" 0 $rc "$out" '"-m", "my-provider/worker"'
out=$($D briefs/sort-fruit-01.md --dry-run --model other/model 2>&1); rc=$?
expect "an unknown model is refused" 2 $rc "$out" "not a tier or id"
out=$($D briefs/sort-fruit-01.md --dry-run --agent nosuch 2>&1); rc=$?
expect "an unknown profile is refused" 2 $rc "$out" "invalid choice"
out=$($D briefs/sort-fruit-01.md --dry-run --claims relative/claims.txt 2>&1); rc=$?
expect "a relative --claims path is refused" 2 $rc "$out" "needs an absolute path"
out=$($D briefs/sort-fruit-01.md --dry-run --claims "$H/claims.txt" 2>&1); rc=$?
expect "an absolute --claims path is accepted" 0 $rc "$out" "DRY RUN ok"

sed 's/- Do not run any git command./- Run git if you like./' briefs/sort-fruit-01.md > briefs/bad-forbidden-01.md
sed -i.bak 's/sort-fruit-01/bad-forbidden-01/g' briefs/bad-forbidden-01.md
out=$($D briefs/bad-forbidden-01.md --dry-run 2>&1); rc=$?
expect "a changed FORBIDDEN block is refused" 2 $rc "$out" "FORBIDDEN differs from the template"
sed 's#- jobs/sort-fruit-01/sorted.txt#- jobs/other-job/sorted.txt#' briefs/sort-fruit-01.md > briefs/bad-path-01.md
sed -i.bak '1s/.*/JOB: bad-path-01/' briefs/bad-path-01.md
out=$($D briefs/bad-path-01.md --dry-run 2>&1); rc=$?
expect "an allowed path outside the job folder is refused" 2 $rc "$out" "not under jobs/bad-path-01/"
cp swarm-bridge/brief_template.md briefs/template-01.md
out=$($D briefs/template-01.md --dry-run 2>&1); rc=$?
expect "the unfilled template is refused" 2 $rc "$out" "REFUSED"
sed 's#- jobs/sort-fruit-01/sorted.txt#- jobs/sort-fruit-01/../escape.txt#' briefs/sort-fruit-01.md > briefs/dots-01.md
sed -i.bak '1s/.*/JOB: dots-01/;s/sort-fruit-01/dots-01/g' briefs/dots-01.md
out=$($D briefs/dots-01.md --dry-run 2>&1); rc=$?
expect "a '..' path is refused" 2 $rc "$out" "bad path line"

# The test database port in FORBIDDEN comes from kit.config.json.
grep -q "127.0.0.1:5435, and only when STEPS name it" briefs/sort-fruit-01.md && pass "the installed example carries the configured port" || fail "example brief port"
grep -q "<<TESTDB_PORT>>" swarm-bridge/brief_template.md && pass "the template keeps the port placeholder" || fail "template placeholder"
python3 -I swarm-bridge/kitconf.py template | grep -q "127.0.0.1:5435, and only" && pass "kitconf template fills the port" || fail "kitconf template"
out=$(SWARM_TESTDB_PORT=5599 $D briefs/sort-fruit-01.md --dry-run 2>&1); rc=$?
expect "a brief with another port than the configured one is refused" 2 $rc "$out" "FORBIDDEN differs from the template"
sed 's/127.0.0.1:5435,/127.0.0.1:5599,/' briefs/sort-fruit-01.md > briefs/port-01.md
sed -i.bak '1s/.*/JOB: port-01/;s/sort-fruit-01/port-01/g' briefs/port-01.md; mkdir -p swarm-job/jobs/port-01
cp swarm-job/jobs/sort-fruit-01/* swarm-job/jobs/port-01/ 2>/dev/null
out=$(SWARM_TESTDB_PORT=5599 $D briefs/port-01.md --dry-run 2>&1); rc=$?
expect "a brief with the configured port passes" 0 $rc "$out" "DRY RUN ok"

# Brief lint: what Swarm is bound to refuse is refused before anything runs.
lintcase() { # lintcase ID SED_EXPR: a copy of the sample brief as job ID, with SED_EXPR applied
  sed "1s/.*/JOB: $1/;s/sort-fruit-01/$1/g;$2" briefs/sort-fruit-01.md > "briefs/$1.md"
  mkdir -p "swarm-job/jobs/$1"; cp swarm-job/jobs/sort-fruit-01/* "swarm-job/jobs/$1/" 2>/dev/null; :
}
for c in "lint-sh-01|3. Run sh check.sh and keep its output." "lint-bash-01|3. Then bash tools/check.sh." \
         "lint-dot-01|3. Run ./check.sh." "lint-n-01|3. Check the script with sh -n ci.sh first."; do
  id=${c%%|*}; line=${c#*|}
  lintcase "$id" "/^2\. /a\\
$line
"
  out=$($D "briefs/$id.md" --dry-run 2>&1); rc=$?
  expect "lint refuses STEPS that run a script: $line" 2 $rc "$out" "run a shell script"
done
for c in "lint-neg-01|3. Do not run sh check.sh: the controller runs it." "lint-neg-02|3. Never run ./check.sh yourself."; do
  id=${c%%|*}; line=${c#*|}
  lintcase "$id" "/^2\. /a\\
$line
"
  out=$($D "briefs/$id.md" --dry-run 2>&1); rc=$?
  expect "lint lets a negated script line pass: $line" 0 $rc "$out" "DRY RUN ok"
  grep -qF "$line" "briefs/$id.md" && pass "the negated case really holds its line" || fail "negated case not applied: $line"
done
# The other commands Swarm's guard refuses in autonomous mode (STEP_REFUSALS): inline code, package scripts, redirects, temp copies, shell grep.
for c in "lint-pyc-01|3. Run python3 -c 'print(1)' and keep the output." "lint-nodee-01|3. Run node -e 'x' to check it." \
         "lint-bun-01|3. Run bun run typecheck." "lint-bunx-01|3. Run bunx tsc." "lint-redir-01|3. Run cargo test > log.txt." \
         "lint-cp-01|3. Copy it with cp sorted.txt \$TMPDIR/sorted.txt." "lint-grep-01|3. Run grep -n TODO list.txt."; do
  id=${c%%|*}; line=${c#*|}
  lintcase "$id" "/^2\. /a\\
$line
"
  out=$($D "briefs/$id.md" --dry-run 2>&1); rc=$?
  expect "lint refuses a step the guard refuses: $line" 2 $rc "$out" "Swarm refuses this in autonomous mode"
done
for c in "lint-ok-01|3. Run cargo test 2>&1 and copy the output." "lint-ok-02|3. Do not use python3 -c or bun run; never redirect with > log."; do
  id=${c%%|*}; line=${c#*|}
  lintcase "$id" "/^2\. /a\\
$line
"
  out=$($D "briefs/$id.md" --dry-run 2>&1); rc=$?
  expect "lint lets a harmless or negated step pass: $line" 0 $rc "$out" "DRY RUN ok"
  grep -qF "$line" "briefs/$id.md" && pass "the harmless case really holds its line" || fail "case not applied: $line"
done
lintcase lint-pw-01 's#^Write the#Use postgres://app:s3cret@127.0.0.1/db and write the#'
out=$($D briefs/lint-pw-01.md --dry-run 2>&1); rc=$?
expect "lint refuses a URL with a literal password in the brief" 2 $rc "$out" "GOAL holds a URL with a literal password"
n=1
for ph in '{PW}' '${PW}' '$PW' '<password>' '[hidden:PW]'; do
  lintcase "lint-ph-0$n" "s#^Write the#Use postgres://app:$ph@127.0.0.1/db and write the#"
  out=$($D "briefs/lint-ph-0$n.md" --dry-run 2>&1); rc=$?
  expect "lint lets a placeholder password pass: $ph" 0 $rc "$out" "DRY RUN ok"
  grep -qF "app:$ph@" "briefs/lint-ph-0$n.md" && pass "the placeholder case really holds $ph" || fail "placeholder case not applied: $ph"
  n=$((n + 1))
done
lintcase lint-file-01 ''
echo 'url = "postgres://app:s3cret@db/app"' >> swarm-job/jobs/lint-file-01/list.txt
out=$($D briefs/lint-file-01.md --dry-run 2>&1); rc=$?
expect "lint only warns about a password in a job file" 0 $rc "$out" "WARN: jobs/lint-file-01/list.txt holds a URL with a literal password"

out=$(CLAUDE_SKILLS_DIR=$T/skills sh "$repo/adapters/claude-code/install.sh" 2>&1); rc=$?
expect "Claude Code adapter installs into a given skills folder" 0 $rc "$out" "installed $T/skills/swarm-worker-kit/SKILL.md"
grep -q "{{KIT_REPO}}" "$T/skills/swarm-worker-kit/SKILL.md" && fail "adapter left {{KIT_REPO}} unfilled" || pass "adapter fills the repository path"

cd / && rm -rf "$T"
[ $fails = 0 ] && echo "install and dry-run tests: ALL PASS" || echo "install and dry-run tests: $fails FAILED"
exit $([ $fails = 0 ] && echo 0 || echo 1)
