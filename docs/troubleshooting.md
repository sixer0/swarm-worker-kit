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
| REFUSED | a call was refused and the worker stopped correctly (including Swarm's secret filter: a tool error starting "Not written:" or holding `[hidden:NAME]`) | find out why: the gate record, `mode_check.py`, the refused call |
| FALSE REFUSAL | the report (BLOCKED or PARTIAL) claims a refusal, but no tool result was refused and no permission denied | return the job; confirm in the decision log (below); never turn the claim into a lesson |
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

## Confirm a refusal in Swarm's decision log

A worker's report is not evidence that Swarm refused anything: in one wave 3 of 12 reports described refusals that
never happened. Swarm writes every gate decision of a session to its decision log:

    <state dir>/swarm/autonomy/<session>.jsonl

`<state dir>` is Swarm's state folder (on macOS under `~/Library/Application Support/<app id>/`; elsewhere
`~/.local/share` or `~/.config`). `kit.config.json` `gate_dir` names the folder when it is not found by itself
(`python3 -I swarm-bridge/kitconf.py get gate_dir`), and the monitor shows the same records per session. The session
id is on dispatch.py's `JOB` line and in `run.json`.

1. Find the call the report names, by tool and time, in that session's file.
2. A real refusal is a line for that call whose decision is not `allow`, with a `decidedBy`.
   `decidedBy = system:shipped_rule` is a rule Swarm ships (class X): it holds in autonomous mode and the brief must
   route around it (the controller runs the step). Other `decidedBy` values name the setting or consent that refused.
3. `allow` for that call, or no line for it, means the call was not refused. With dispatch.py's FALSE REFUSAL word
   this is the usual case: return the job, and do not record the claimed limit anywhere.
