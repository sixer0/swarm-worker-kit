---
name: swarm-worker-kit
description: Use Swarm (the user's locally installed on-prem agent app, profiles build and swarm-coder) as Claude's worker pool - Claude stages a queue of briefs, runs 8-12 Swarm jobs at once through pipeline.py, lets Swarm run each row's check job, then verifies and quality-checks each finished row itself (hidden checks, a diff reading, the check job's findings tested) while the rest still run, and runs review rounds. Load whenever the user says to use Swarm, Swarm Coder or "the worker", asks to delegate, offload or parallelise work to Swarm, mentions swarm jobs, the swarm monitor or the bridge. Also load before any `swarm run` or `swarm serve` call.
---

# Swarm as Claude's worker pool (Swarm worker kit)

The full, harness-neutral guide is `{{KIT_REPO}}/AGENTS.md`. Read it before the first job of a session; it holds
the rules that do not bend, the loop and the pipeline. This skill adds only what is specific to Claude Code.

Kit home: `$SWARM_WORKER_HOME`, default `~/SwarmWorker`. Tools: `<home>/swarm-bridge/`. Repository (docs,
examples, controller prompts): `{{KIT_REPO}}`.

## Rules that do not bend (summary; AGENTS.md section 1 is the authority)

1. Consent and approvals are the user's: never run `ready.sh`, `autonomy.sh on` or `confirm_change.py`; ask the user
   to run `sh <home>/swarm-bridge/ready.sh` in a terminal and type yes. Never answer a consent prompt for them.
2. Never close, kill, restart or abort Swarm, its server or a job. On a hang, report the session id and stop.
3. Never read or print `swarm-bridge/.password`. Never `swarm run --auto`. Never git inside `swarm-job`.
4. Real project files only with the user's yes for that project; show the exact file list first. Copies only.
5. Nothing irreversible or outward is delegated.
6. Keep your shell out of `swarm-job/` and `evidence/` while jobs run: Claude Code leaves `.claude/.cc-writes` in
   any folder its shell enters, and the path watch reports it as the worker's change.
7. Hidden checks live in your session scratchpad, never in the kit home.
8. One acceptance path: Swarm's check job for the row, then your own verification and quality control. Draft, code and
   check are separate jobs with their own ids and briefs. Acceptance is yours alone.

## Claude Code specifics

| Need | In Claude Code |
|---|---|
| Run Swarm calls (loopback) | The Bash sandbox blocks loopback, so run `pipeline.py`, `dispatch.py` (not `--dry-run`), `mode_check.py` and `bridge.py` in a Terminal panel tab (`run_in_terminal`), never through sandboxed Bash |
| Wake on each finished job | arm the Monitor tool on `<home>/pipeline/<name>/events.log` with the filter `START\|END\|STOP\|BLOCKED\|PAUSED\|WAIT\|DRAINED\|WARM\|CLEAN\|AFTER\|GATED\|ONEND`; each END is one notification. Do not poll |
| Reading subagent (your instrument, optional) | an Agent call (general-purpose, `run_in_background: true`, session model, never downgraded) with `{{KIT_REPO}}/controller/verify_review_prompt.md` to test a check job's findings, or `spec_review_prompt.md` for a draft. Its report is evidence for your verification, not a second acceptance step |
| Brief gate | `python3 -I {{KIT_REPO}}/controller/brief_review.py <brief>...` before every dispatch (a plain Bash call: it reads files only), then `dispatch.py --dry-run` |
| Merge of a wave | one more background Agent call; spot-check its key claims yourself |
| Hidden checks | the session scratchpad; record their sha256 |
| Approvals | ask in chat, one question each |

## The loop (AGENTS.md section 2)

1. Choose: only "assign" work in `{{KIT_REPO}}/docs/capabilities.md`.
2. Stage: job ids `<task-words>-<coder|build>-<n>[-review<k>]`; inputs into `swarm-job/jobs/<id>/`; briefs from
   `swarm-bridge/brief_template.md` (FORBIDDEN and REPORT byte-identical); `worker-deep-thinking` and
   `worker-quality` under SKILLS TO LOAD in every brief, `jobs/<id>/THINKING.md` in ALLOWED PATHS, plus
   `worker-coding` and `worker-refusals` for code; at most 6 rules per job; brief gate and `dispatch.py --dry-run`
   on every brief (`{{KIT_REPO}}/docs/prompt_engineering.md`).
3. Pre-flight: `python3 -I -W ignore swarm-bridge/mode_check.py` prints `"on": true, "externalChange": [], "bypass": true`.
4. Pipeline: `cd <home> && python3 -I -W ignore swarm-bridge/pipeline.py queues/<name>.json` in a Terminal tab;
   Monitor on its events.log.
5. On each END: copy outputs out by absolute path, read the result word and `changes.txt`, stage the row's next
   call (code after an approved draft, the Swarm check job after code, a fix after a returned check), keep refilling.
6. Judge after the row's check job: result word, `changes.txt` (NOISE, CLAIMED, ARTIFACT, OTHER-JOB and SWARM-OWN
   lines never make CHECK), edit counts and `cmp`, hidden checks, `code_gate.py`, the whole diff, the report against
   `events.jsonl`, the check job's findings against the code, `THINKING.md` against the result, a quality review.
   Accept only after hidden checks and a clean diff reading. A result word other than ok is a brief defect first.
7. Review rounds: two at most; name broken rules, never hidden inputs.
8. Record results and verdict changes.

## Extending

You may write or improve worker skills (`{{KIT_REPO}}/worker/skills/`) and try Swarm on new use cases or scenarios
when the work needs it (AGENTS.md section 4): synthetic trial first, before/after counts, verdict recorded in
`{{KIT_REPO}}/docs/capabilities.md`. The rules that do not bend still hold.

## Setup

- `sh {{KIT_REPO}}/install.sh` installs or updates the kit home; it never touches jobs, evidence, records or
  `.password`. Then set the model ids in `<home>/kit.config.json`.
- The user starts the server (`sh <home>/swarm-bridge/start_swarm.sh`) and gives consent (`ready.sh`).
- Monitor: `python3 -I -W ignore <home>/swarm-bridge/bridge.py` in its own Terminal tab, http://127.0.0.1:47611.
- Database jobs: `sh <home>/swarm-bridge/testdb.sh up` (throwaway Postgres, Docker; ask the user once before the first
  wave that uses it), name it in STEPS, and `testdb.sh sweep <prefix>` after each wave. Loopback again: run it in a
  Terminal tab.
