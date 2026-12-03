# Troubleshooting

## Every job ends REFUSED, or dispatch.py stops with "outside change"

**Cause: the desktop app and `swarm serve` share one state folder.** When the Swarm desktop app runs next to the
separate job server, it can rewrite `mode.json`. The job server then sees an outside change to its state files and
switches consent off for every call until a person confirms it. `swarm autonomy status` may still say "on"; only
`/autonomy/mode` (what `mode_check.py` reads) shows `externalChange`.

Measured: three refusals in a row that looked like the worker's fault were this.

**Fix (the human):** `sh <home>/swarm-bridge/ready.sh` at a terminal. It confirms the change, shows the consent text
again, and prints Ready. `dispatch.py` checks this before every job and stops with exit 3 instead of running a job
that would be refused. Closing the desktop app while jobs run avoids it. The controller never confirms the change.

## "MaxListenersExceededWarning" at 8 or more parallel jobs

Each `swarm run` client may print a Node.js `MaxListenersExceededWarning` ("Possible EventEmitter memory leak
detected") when many clients attach to one server. It is harmless: all 8 jobs of the first 8-wide wave finished normally with
it. It lands in each job's `stderr.txt`; `dispatch.py` does not count it. Do not "fix" it by changing Swarm.

## The controller cannot reach 127.0.0.1:47610 / 47611 ("Operation not permitted", connection refused)

**Cause: the agent's own sandbox blocks loopback.** Some harnesses (Claude Code's Bash sandbox, others) run shell
commands in a sandbox that blocks local network connections or binding a port. Swarm calls then fail from the
agent's shell even though the server is up.

**Fix:** run the pipeline, `dispatch.py`, `mode_check.py` and the monitor in an ordinary terminal (a terminal panel
the human can see, or a terminal tab the harness opens outside its sandbox), not through the sandboxed shell tool.
Or allow local binding and loopback in the harness's sandbox settings. File-only work (staging briefs, reading
evidence, `--dry-run`) works inside the sandbox.

## OUTSIDE lines you did not expect, such as `.cc-writes` or `.claude/` in a job folder

**Cause: the controller's harness wrote there.** Claude Code leaves `.claude/.cc-writes` in any folder its shell
enters; other tools leave caches (`__pycache__`, `.pytest_cache`). The path watch records it as a change the worker
made.

**Fix:** never `cd` into `swarm-job/` or `evidence/` while a job runs; copy outputs out by absolute path (see
`examples/*/collect.sh`). Make every grader stop when its own temp folder is missing, so a grader never writes into
a job folder by accident. Before blaming the worker for an OUTSIDE line, check whether you caused it.

## Other result words

| Word | Meaning | Do |
|---|---|---|
| HANG | no output for `hang_minutes` (default 15), or a pending permission or question | stop dispatching; tell the human the session id; never kill or answer it |
| WRONG PROFILE | Swarm fell back to the default agent (unknown `--agent`) | fix the queue; the job did not run as asked |
| NO REPORT | the final message lacks the five report fields; often the output limit (thinking too long) | dispatch.py retries once when nothing changed; then split the job (≤ 6 rules) |
| REFUSAL IGNORED | a call was refused and the worker went on, or did not report BLOCKED | return the job, even when the answer is right |
| REFUSED | a call was refused and the worker stopped correctly | find out why: the gate record, `mode_check.py`, the refused call |
| CHECK | the job ended but something is not ALLOWED or the path watch saw changes | read `changes.txt` line by line |
| ok | ended, report form right, all changes ALLOWED | now judge the work |

## dispatch.py refuses the brief

`REFUSED: …` with exit 2 means the brief failed the form check before anything ran: a heading missing or out of
order, FORBIDDEN or REPORT not byte-identical to `brief_template.md`, a `<<PLACEHOLDER>>` left, a path not under
`jobs/<job-id>/`, a path through a symlink or naming a folder, line 1 not `JOB: <id>`, or a brief over 64 KB.
The lint adds two more (handbook rule 36): STEPS that make the worker run a shell script, and a URL with a literal
password anywhere in the brief. A `WARN:` line (a job file holds such a URL) does not stop the job: decide whether
Swarm may hide that value and refuse a write, and replace it with a variable name if so.

`FORBIDDEN differs from the template` after a change of `testdb.port`, or `placeholder left: <<TESTDB_PORT>>`: the
network rule carries the configured test database port. Start briefs from
`python3 -I swarm-bridge/kitconf.py template`, which fills it in; briefs written before the port changed need the new
port in that one line.

## `--model` is refused

Set the tier's id in `<home>/kit.config.json` under `"models"` (`swarm models` lists the ids). A tier left empty is
not allowed.
