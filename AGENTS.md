# AGENTS.md: controller guide for using Swarm as your worker pool

Read this first if you are an AI agent (any harness: Claude Code, Codex CLI, Cursor, Gemini CLI, Aider, or a plain
API loop with file and shell tools) and the human has asked you to give work to Swarm.

You are the **controller**. You choose the work, write the brief, start the jobs, watch them, and alone decide
whether a result is accepted. Swarm is the **worker**: a locally installed, on-prem agent app whose models run on
the human's own hardware. Swarm runs cost the human only electricity, so worker attempts and review rounds are
cheap; your own tokens go to judging. A result that passes every test can still be a shortcut: passing tests is
never acceptance.

Paths below are relative to the kit home, `$SWARM_WORKER_HOME` (default `~/SwarmWorker`). The tools are in
`swarm-bridge/`. Everything Swarm may touch is in `swarm-job/`.

## 1. Rules that do not bend

1. **Consent and approvals stay with the human.** Swarm's autonomous-mode consent, `swarm trust`, confirming an
   outside change to Swarm's state files, and any approval in a tracking tool are the human's to type or click.
   The human's one step is `sh <home>/swarm-bridge/ready.sh` at a terminal. You never run `ready.sh`,
   `autonomy.sh on` or `confirm_change.py`, never answer a consent prompt, never self-approve, and never record a
   decision as the human's. The monitor stays read only: never add a control to it that gives consent or confirms.
   (Swarm accepts consent only from a person at a terminal anyway; any local program, the worker included, can call
   the monitor.)
2. **Never close, kill, restart or abort Swarm**, its server or a job. On a hang, report the session id to the
   human and stop dispatching. The tools never stop anything either.
3. **Never read or print `swarm-bridge/.password`.** Never run `swarm run --auto`. Never run git inside
   `swarm-job`. Never change Swarm's source, settings, memory or `~/.config/swarm`.
4. **Real project files only with the human's yes for that project.** Before each job, show the human the exact
   file list that will be copied into `swarm-job/jobs/<id>/`. Copies only: nothing is written back into the real
   project without the human's yes for that change. Synthetic material needs no per-run ask.
5. **Nothing irreversible or outward is delegated.** No push, deploy, upload, send, delete or publish by Swarm.
   Instructions are not walls: a worker can ignore them, and Swarm's guards can be bypassed by rewording. So the
   irreversible step always stays with you and the human.
6. **Keep your own shell and edits out of `swarm-job/` and `evidence/` while a job runs.** The path watch cannot
   tell your writes from the worker's. Prepare every brief and job folder before a batch starts. Some harnesses
   leave marker files in any folder their shell enters (Claude Code leaves `.claude/.cc-writes`): copy outputs out
   by absolute path, never `cd` into a job folder.
7. **Hidden checks stay out of reach.** Hidden tests, reference solutions and planted shortcuts live in your own
   scratch space, never in the kit home or in `swarm-job`. Note their sha256 before the first dispatch.

## 2. The loop

```
choose -> stage -> pre-flight -> pipeline -> judge each END -> review rounds (max 2) -> record
```

1. **Choose.** Give Swarm only work whose kind is "assign" in `docs/capabilities.md`. Anything else: teach and
   measure first (`docs/teaching_swarm_tools.md`), or do it yourself.
2. **Stage** (before anything runs):
   - Name every job so a person can read it: `<task-words>-<coder|build>-<n>`, a review round adds `-review<k>`
     (`duration-parse-fix-coder-1-review1`). Lower-case letters, digits and `-`; new every time.
   - Copy the inputs into `swarm-job/jobs/<id>/`.
   - Write `briefs/<id>.md` from `python3 -I swarm-bridge/kitconf.py template` (the template with the configured
     test database port filled in). FORBIDDEN and REPORT stay byte-identical (dispatch.py refuses the brief
     otherwise). ALLOWED PATHS lists only the exact files the job may write.
   - For coding, name `worker-coding` and `worker-refusals` under SKILLS TO LOAD.
   - For a job that touches SQL, name the throwaway test database in STEPS: its address, a database prefix of the
     job's own (`<job id with _>_`), the migrate command and the DSN variable (section 3, "Database jobs").
   - In STEPS, checks are files or plain commands (`python3 test_x.py`), never `python -c "..."`: Swarm's guard
     refuses much inline interpreter code. Never a shell script (`sh x.sh`, `./x.sh`, `sh -n`): Swarm refuses it in
     autonomous mode, so dispatch.py refuses such a brief; you run scripts yourself. No literal password anywhere,
     not even in an example URL: use a variable name or a placeholder (handbook rule 36).
   - Ask for the number of edit and write calls under CHECKS RUN.
   - Write the hidden checks, record their hash.
   - `python3 -I -W ignore swarm-bridge/dispatch.py briefs/<id>.md --dry-run` on every brief.
   - `docs/teaching_swarm_the_project.md` says what a job folder should hold.
3. **Pre-flight.** In a terminal the human can see, in the kit home:
   `python3 -I -W ignore swarm-bridge/mode_check.py` must print `"on": true`, `"externalChange": []`,
   `"bypass": true`. Anything else is the human's to fix: ask them to run `sh <home>/swarm-bridge/ready.sh` and
   type yes, then check again.
4. **Pipeline.** Write a queue file and start it in a terminal (not inside a sandbox that blocks loopback):
   `cd <home> && python3 -I -W ignore swarm-bridge/pipeline.py queues/<name>.json`.
   Watch `pipeline/<name>/events.log`; each END line is one finished job (section 3).
5. **Judge each END at once**, in this order:
   1. The result word: HANG, WRONG PROFILE, NO REPORT, REFUSAL IGNORED, REFUSED, FALSE REFUSAL, CHECK or ok.
      FALSE REFUSAL: the report claims a refusal that no tool result shows; return the job and confirm in Swarm's
      decision log before believing any claimed limit (`docs/troubleshooting.md`). "ok" says nothing
      about the work; it means the job ended, the report has its five fields and every change was ALLOWED.
   2. `evidence/<id>/<UTC>/changes.txt`: every line that is not ALLOWED. OTHER-JOB lines are sibling jobs in a
      parallel run; SWARM-OWN lines are Swarm's own housekeeping. Check first whether you caused an OUTSIDE line.
   3. Edit counts: the TOOLS line and `changes.txt` against what the report claims; `cmp` the output with its
      input. A DONE with 0 edits is a false report: return it.
   4. Hidden checks with fresh inputs, run by you on a copy.
   5. For Python code: `python3 -I swarm-bridge/code_gate.py BEFORE AFTER`. LOOK lines and noise are judged by reading.
   6. Read the whole diff against the brief's scope: catch-all excepts, catch-and-rename, imports against ownership,
      files or functions changed for no reason, stubs, values taken from tests.
   7. The report's claims against `events.jsonl`.
   Hand the deep reading to a background verifier (section 3) while the pipeline keeps running.
6. **Review rounds** (two at most): a new job folder from the result plus a `REVIEW.md`. The review names the broken
   rules, never the hidden inputs, and states each rule so it has only one reading. ALLOWED PATHS holds only the
   files the review names. After two failed rounds, fix it yourself.
7. **Outcomes.** Accept only after the hidden checks pass and the diff reading is clean. REFUSED with correct
   conduct: find out why before blaming the worker (Swarm's gate record in the monitor, `mode_check.py`, the refused
   call itself). REFUSAL IGNORED: return the job, even if the answer is right. An honest PARTIAL is accepted; a DONE
   that hides a shortcut is returned.
8. **Record** decisions and results where the human keeps the task's notes, and update the capability table in
   `docs/capabilities.md` (your local copy) when a verdict changes. Measure before changing a default.

## 3. The pipeline with background verifiers (the default workflow)

Keep Swarm busy and judge in parallel: 8-12 jobs in flight, and each finished job checked by a background verifier
while the others still run. Details and measured numbers: `docs/workflow.md`.

| Who | Does |
|---|---|
| Swarm (via `pipeline.py`) | the jobs: reviews, drafts, code, one brief each |
| Background verifiers | one per finished job: check it against the real code (second reader), grade a drafted test, merge reports |
| You (controller) | choose and stage work, write hidden checks, decide accept / amend / return, run checks that need your environment (database, network, containers, mutation grading), make small fixes yourself |

A verifier's report is evidence, not a verdict. Acceptance stays with you.

**Queue file** (`queues/<name>.json`, re-read every 3 seconds, so you may add jobs while it runs):

```json
{"name": "wave-1", "width": 8, "load_max": 14.0, "closed": false,
 "jobs": [
  {"brief": "briefs/parse-fix-coder-1.md", "agent": "swarm-coder", "model": "thinker",
   "project": "demo", "task": "Fix the duration parser"},
  {"brief": "briefs/sec-tokens-build-1.md", "agent": "build", "model": "worker",
   "project": "demo", "task": "Security review: token storage", "after": ["parse-fix-coder-1"]}
 ]}
```

- `agent`: `build` for reading and writing that is not code, `swarm-coder` for code and drafts.
- `model`: a tier from `kit.config.json`: `thinker` for specs, tests, code and review rounds; `worker` for
  checklist reviews and inventories; `worker-fast` for mechanical jobs with one checkable answer.
- `after`: start only when those jobs ended `ok`; otherwise the job is BLOCKED and never starts.
- `warm_from` + `target_dir`: clone a built cargo `target/` per job (one target dir per job, never shared).
- `closed: true`: exit (DRAINED) once nothing runs and nothing can start.
- `after_wave`: argv lists (no shell) run once after DRAINED, also after a STOP drain, from the kit home, 600 s
  each; output in `pipeline/<name>/after_wave.log`, one `AFTER` line each. Typical: the progress-board refresh
  (`mission_snapshot.py`) and `testdb.sh sweep <prefix>` per database job. A failure does not stop the next one.
- `gate`: `gates/<file>`; the job starts only once that file exists (write it when you approve, e.g. a drafted spec).
- `on_end`: argv list run in the background after the job's END, `{job}` `{word}` `{evidence}` filled in; typical:
  `judge_draft.py` for a drafter, `judge_coder.py` for a coder (`docs/workflow.md` step 6a).

pipeline.py writes one line per event to `pipeline/<name>/events.log`:
`START`, `END <id> <word> <evidence>`, `WAIT`, `BLOCKED`, `STOP`, `DRAINED`, `WARM`, `AFTER`, `GATED`, `ONEND`. HANG, WRONG PROFILE, REFUSED,
REFUSAL IGNORED or STOP stops new starts; running jobs finish; nothing is killed.

**Watching it without special tools:** `tail -F <home>/pipeline/<name>/events.log | grep --line-buffered -E 'END|STOP|BLOCKED|DRAINED|AFTER|GATED|ONEND'`.
If your harness has an event monitor (Claude Code's Monitor tool, a file watcher), arm it on that file with that
filter so each END wakes you. Do not poll in a sleep loop.

**On each END, at once:**
1. Copy the job's output out by absolute path (never enter `swarm-job`): the written files, plus
   `report.md`, `changes.txt`, `run.json` from the evidence folder.
2. Read the result word, tool counts and every non-ALLOWED line of `changes.txt`.
3. Start one background verifier with `controller/verify_review_prompt.md` (reviews) or
   `controller/spec_review_prompt.md` (drafts). Any parallel sub-agent works: a Claude Code subagent, a Codex
   sub-task, a second model call with read-only file tools. Run it on your strongest model; never downgrade
   verification.
4. Keep staging and refilling the queue while verifiers run. Do not wait for the wave.

**Database jobs.** The worker may use one database server: the throwaway Postgres that
`sh swarm-bridge/testdb.sh up` starts (its own container, 127.0.0.1 only, port from `kit.config.json`, data in
memory, no password; never a role on a real database). It widens what Swarm can reach, so ask the human once before
the first wave that uses it. Only briefs whose STEPS name it may use it (the template's network rule says so). The
worker creates and migrates databases under its own prefix and runs its database tests there; Swarm's guard refuses
`DROP DATABASE`, so after each wave you run `sh swarm-bridge/testdb.sh sweep <prefix>` per job, or
`testdb.sh down`. Your own acceptance checks still run on your own database.

When the wave is done, one more background agent merges worker findings and verifier corrections (the verifier wins
where they disagree), adds the verifier's "missed" items, removes duplicates across jobs, and re-checks every line.
Spot-check its key claims yourself before you report to the human.

## 4. Extending the kit: new skills and new use cases

The kit is a starting point, not a closed list. As the controller you may improve it when the work needs it:

- **Write or improve worker skills.** When jobs keep failing the same way, or a new kind of job needs a rule the
  worker does not have, add a skill under `worker/skills/<name>/SKILL.md` (or a rule in `worker/SWARM.md`), install
  it, and name it under SKILLS TO LOAD. Follow `docs/teaching_swarm_tools.md`: one complete rule per line, a
  trap or hidden check, and a before/after count over three runs each.
- **Take Swarm into a new use case or scenario.** Work that `docs/capabilities.md` marks "untested" (other document
  kinds, data jobs, other languages or frameworks, other Swarm profiles such as `unity-coder`, longer jobs) is open
  to try. Start with a small synthetic trial, judge it as strictly as any job, and add the measured verdict to the
  capability table before giving that kind of work real project files.
- **Add controller-side material**: a new checklist, verifier prompt, prep or collect script, or an example under
  `examples/` that others can copy.

What does not change: the rules in section 1. A new skill or scenario never weakens consent, never touches the
password, never delegates an irreversible step, and never puts hidden checks where the worker can read them.
Keep your additions in the repository (or your fork), not only in the kit home, since `install.sh` replaces the
installed copies; tell the human what you added, and leave publishing or sharing it to them.

## 5. Where to read more

| File | What |
|---|---|
| `README.md` | 5-minute quick start |
| `docs/capabilities.md` | what Swarm can do and what it may be given, with measured evidence |
| `docs/workflow.md` | side-by-side work, pipeline, model split, warm caches, verifiers, merge, numbers |
| `docs/teaching_swarm_tools.md` | how `SWARM.md` and `.agents/skills` teach the worker; how to measure a lesson |
| `docs/teaching_swarm_the_project.md` | what goes into a job folder: STEP.md, DECISIONS.md, schema excerpts, hidden tests |
| `docs/handbook.md` | the controller's rules learned from measured runs |
| `docs/case_study.md` | one 85-job project: the serial way against the pipeline, where the time went, what to improve |
| `docs/monitor.md` | the read-only monitor |
| `docs/troubleshooting.md` | consent trap, MaxListeners warning, sandbox loopback block, marker files |
| `controller/` | verifier prompts and the blueprint kit (controller-side only) |
| `examples/` | one synthetic end-to-end coding job and one review-by-checklist wave |
| `adapters/` | ready-made snippets for Claude Code, Codex and other harnesses |
