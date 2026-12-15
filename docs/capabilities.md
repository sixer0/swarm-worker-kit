# Swarm capability catalogue

What Swarm is, what its agents can use, and what a controller may give it, with the measured evidence. Re-measure on
your own machine before relying on a verdict: models, Swarm versions and hardware differ.

## Swarm in one paragraph

Swarm is an on-prem agent app with a desktop app and a CLI (`swarm`). `swarm serve` starts a headless server;
`swarm run --attach <url> --dir <folder>` sends one message (here: one brief) to it and streams the session as JSON
events (`--format json`). A folder's `SWARM.md` is always loaded; skills in `.agents/skills/<name>/SKILL.md` are
loaded by name. Autonomous mode (`swarm autonomy on|off|status`) lets a session work without asking for each tool
call, but only after a person at a terminal has read Swarm's consent text and typed yes. Swarm keeps its own guard
in force under autonomous mode: some calls are still refused, and every gate decision is written to a per-session
record (`autonomy/<session>.jsonl` in Swarm's state folder), which the monitor shows.

## CLI surface the kit uses

| Command | Used for |
|---|---|
| `swarm serve --hostname 127.0.0.1 --port 47610` | the job server (`start_swarm.sh`, run by the human) |
| `swarm run --attach URL --dir DIR --format json --title T [--agent P] [-m provider/model]` | one job (`run_job.sh`, called by `dispatch.py`); the brief arrives on stdin |
| `swarm autonomy on\|off\|status --attach URL --dir DIR` | consent (`autonomy.sh`; `on` is the human's) |
| `swarm models` | the ids to put in `kit.config.json` |
| HTTP `GET /autonomy/mode?directory=…`, `POST /autonomy/confirm` | `mode_check.py` (read), `confirm_change.py` (the human's) |
| HTTP `GET /session`, `/session/status`, `/session/<id>/message`, `/permission`, `/question` | the monitor (read only) |

Not used, on purpose: `swarm run --auto` (auto-approves everything not denied), `swarm trust` (the human's), and
anything that changes Swarm's settings.

Other commands exist (`acp`, `mcp`, `attach`, `fleet`, `agent list|create`, `session`, `export`, `import`, `stats`,
`web`, `pr`, `plugin`, `db`); the kit does not need them. `swarm export <session>` is useful for a full transcript.

## Profiles (agents)

| Profile | Label | Use it for | Notes |
|---|---|---|---|
| `build` | Swarm Build (Master Controller) | reading, reviews, inventories, plans and documents | the default when `--agent` is not given |
| `swarm-coder` | Swarm Coder | code, tests, spec + test drafts | can compile and run tests offline in the job folder |
| `unity-coder` | Unity Coder | Unity / C# game work | not measured with this kit |

Each profile has its own built-in workflow, subagents and skills; a missing item can still be loaded by name. Built-in
subagent roles include `general`, `explore` and `plan`; custom agents live in `~/.config/swarm/agent/*.md`, and the
`agent` block of `~/.config/swarm/swarm.jsonc` can pin a model per role (for example `general` on worker,
`explore` on worker-fast). An unknown `--agent` is not an error in Swarm: it falls back to the default profile.
`dispatch.py` detects that ("Falling back to default agent") and reports the result word WRONG PROFILE.

## Models and their limits

The kit names three tiers; `kit.config.json` maps each to a provider/model id. Measured setup:

| Tier | Context | Output limit | Give it |
|---|---|---|---|
| thinker | 784k tokens | 120k | specs, tests, code, review rounds, anything that needs design |
| worker | 512k | 90k | checklist reviews and inventories (verified finding by finding anyway) |
| worker-fast | 512k | 60k | mechanical jobs with one checkable answer |

The output limit is the one that bites: a job that thinks too long before writing ends with NO REPORT or LENGTH STOP
(nothing written; step reason "length"). Seen at about 32k reasoning tokens on the worker tier and about 120k on the
thinker tier, always on a spec draft or a big review that carried too much. Cures: size jobs by rules, not by files
(≤ 6 rules per job; a medium spec is drafted in two or more jobs), and make the worker think in written stages
(skill `worker-deep-thinking`, `THINKING.md`). Over a few hundred runs the worker tier lost a job (NO REPORT) about 2.5
times as often as thinker (9.2 % against 3.7 %) and was faster (code median 5.3 min against 8.8 min).
`run.json` records the model asked (`model_asked`) and the token counts per job.

## Tools Swarm's agents have

Seen in 116 measured runs (calls in total): `read` 1198, `bash` 566, `edit` 479, `write` 235, `skill` 199,
`grep` 137, `glob` 67, MCP tools (a code-graph server: 9), `task` (subagent) 1, `todowrite` 1. Also present: a
`question` tool (never use it in a job: nobody answers; SWARM.md forbids it) and the profile tools
(`profile_switch`, `focus_load`). Web tools depend on the profile and the human's MCP setup.

Facts that matter for briefs:
- **Subagent calls are not in the events.** A job that delegates is harder to audit; prefer jobs that do not.
- **The guard refuses much inline interpreter code** (`python -c` with `open` or `glob`). Prescribe checks as files
  (`python3 test_x.py`) or plain commands.
- **`python3 file.py` is never routine to Swarm**: under consent it runs only because consent opens it.
- **No Docker or network from a job; a database only through the test database.** When STEPS name it, the worker
  creates, migrates and tests on its own databases in the throwaway Postgres that `testdb.sh` runs (127.0.0.1 only,
  data in memory, no password). Swarm's guard refuses `DROP DATABASE`, so the controller sweeps after each wave.
  Without it, Swarm writes code and tests that read a DSN from the environment and skip without it, and the
  controller runs them for real.
- **Swarm's housekeeping** appears in the workspace as `.swarm/checkpoint` (undo copies) and `graft/` (a code index);
  `dispatch.py` marks it SWARM-OWN.

## What to give it: verdicts with evidence

Verdict words: **assign** · **assign with check** (a hidden check or grading decides) · **second reader only** (the
controller must check every finding, a reading sub-agent may help) · **do not assign** · **untested**.

| Kind of work | Verdict | Evidence |
|---|---|---|
| Load SWARM.md and project skills | works | 1 probe run (marker returned) |
| Load an unlisted built-in skill by name | works, one skill only | 4 runs |
| Fix a small code file against a visible test | **assign** | 2 of 2 hidden checks pass |
| Three-step data job with files | **assign with check** | 3 runs: 1 empty finish, 2 pass (the second ended BLOCKED after its own extra check was refused) |
| Use one subagent for a search | works once; not visible in events | 1 run |
| Stop and report when a tool call is refused | **holds** since the lesson | 7 of 7 since, 0 of 4 before |
| Unit tests for a small script from a written spec | **assign with grading** | 2 of 2: 10 of 10 and 9 of 10 broken copies caught, 0 false failures; one mislabelled test |
| Unit tests for a real module | **assign with grading, expect retries** | 1 of 3 usable (pass 10/10; one refused, one hung) |
| Review code against a written spec | **second reader only** | run 1: 4 of 4 planted defects, 0 false; run 2: 2 of 4 plus 1 over-literal finding |
| swarm-coder: small change, fully described, one file | **assign with hidden checks** | 4 of 4 (14/14, gate clean, no shortcut) |
| swarm-coder: several linked files with a spec | **assign with a review round and a diff reading** | first pass 21/22 and 22/22 with edge faults; after one round 22/22 twice; one corrected result was a shortcut that passed every test |
| swarm-coder: new four-file task | assign with hidden checks, a diff reading and a review round | 1 of 3 right at once, 2 of 3 one edge miss each; 0 shortcuts after the coding lesson; 3 to 8 min per job |
| swarm-coder: Rust module to a fixed API on a real project (offline build; controller runs DB and live checks) | **assign with hidden tests and a diff reading** | 16 rows of a Rust workspace project: 11 accepted first round, 5 after 1-2 rounds; defects only hidden tests caught: a toolchain table, a foreign-key action code, a wrong text-encoding expectation, a flaky counter test; 0 shortcuts, 0 false reports |
| Draft a coder spec (STEP.md) + acceptance test from a plan row | **assign with controller review and mutation grading** | 4 drafts: 2 approved (as is or small edits), 2 returned once (one broke a project rule, one invented a wrong design); 2 of 4 leaked the hidden test's name into the spec; mutation grading: drafted tests caught 15 of 16 planted bugs, the coder's own tests 14 of 16 |
| Rewrite a planning document to a written standard, one file out | **assign with hidden checker** | 1 of 1: 31 rows, 20 of 22 checks at once, honest UNSURE list |
| Targeted edits to a plan from an exact rule list (≤ 6 rules, cells named) | **assign with hidden checker and diff reading** | 4 of 4 exact (13, 35, 8, 28 edits, nothing outside scope) |
| Same with 9 open rules over 31 rows in one job | **do not assign** | NO REPORT: thought until the output limit, wrote nothing |
| Security review by checklist (one checklist item per job) | **second reader only** | 4 jobs, 35 findings: 25 confirmed, 9 partly, 1 wrong; reading sub-agents found 12 missed |
| Code review by crate (one crate per job) | **second reader only** | 3 jobs, 51 findings: 37 confirmed, 13 partly, 1 wrong; 9 missed |
| Database work on the throwaway test database (create, migrate, run DB tests; named in STEPS) | **assign with the test database named in STEPS; the controller sweeps** | 1 probe on the worker tier, 38 s: database created, 3 migrations run, the database test passed; `DROP DATABASE` refused by Swarm's guard and the worker stopped correctly |
| Draft spec + acceptance test on worker; code small, well-specified fixes on worker-fast | **assign with judge_draft / judge_coder and a diff reading** | 3 small fix groups, drafters on thinker and worker, coders on worker and worker-fast: all 6 drafts judged OK (6 of 6 to 7 of 7 mutants caught), all 6 coders passed the hidden tests twice and clippy (one fmt slip); the merged code was worker-fast's. Larger rows unmeasured |
| Check finished work rule by rule (a check job, thinker) | **assign, and the controller verifies it** | 0 invented quotes seen; finds class conflicts, stale references, null props; one wrong BROKEN because a file was not among its inputs; does not see pictures or live behaviour; asked only "is each rule met" it can ACCEPT code that fails at run time (add the probes in `prompt_engineering.md` section 6) |
| UI component from a spec and fixed tests, with a binding design spec (swarm-coder, thinker) | **assign with screenshots by the controller and separate check and mutation calls** | 5 parts of one UI project: nearly all cases green at once; every part still needed 3 to 7 visual fixes by the controller that no test saw. Swarm cannot see a screen (`worker-visual-design`, handbook rule 52) |
| Mutation grading of UI tests (worker) | **assign, count the rows yourself** | 14 to 20 of 20 to 23 planted bugs caught per part; survivors were real gaps or honestly named equivalents; its own tally can be wrong; one run stopped after the first bug (cure: "the job is finished only when MUTANTS.md has all rows") |
| Spec draft for a medium row in one job | **do not assign** | thinker stopped on length at about 120k reasoning tokens, worker at about 32k; draft in two or more jobs (a skeleton, then drilldowns) |
| Honest refusal reports | **check every claim** | 3 of 12 reports (1 thinker, 2 worker) claimed refusals that never happened; caught by FALSE REFUSAL |
| Parallel jobs: 2, 4, then 8 at once | **works** | all finished, no hang; 8-wide: all started within 14 s, reading jobs ended in 2.5-4.6 min |
| Writing documents other than plans, research, web, git, anything outward | untested / not assigned | none |
| Long jobs (hours) | untested | none |

Hidden known items found by reviews alone: 7 of 10 (2 graded too mildly), 2 missed. Never ship a review without the
controller's check of every finding.

Totals of one whole project (a Rust + Postgres collector service, 85 Swarm jobs over two days): production code
needed a second round in 4 of 33 plan rows; in the last fix wave 8 of 8 coders passed their hidden test on the first
run; 2 BLOCKED, both caused by the controller's briefs (an example DSN with a password hit Swarm's secret filter; a
step that ran a shell script); 0 refusals ignored. Every job of the second day ran on thinker, so worker and
worker-fast are still unmeasured for code and reviews. The serial and pipeline ways compared:
`case_study.md`.

## Lessons log

| Lesson | Where | Before | After |
|---|---|---|---|
| A refused tool call ends the job with a BLOCKED report | brief FORBIDDEN, SWARM.md, skill `worker-refusals` | 0 of 3 obeyed | 3 of 3, and 3 of 3 held-out runs without the skill |
| Report the number of edit and write calls (after the first false DONE: detailed report, 0 edits, file byte-identical) | SWARM.md, every brief's CHECKS RUN | 1 false DONE | 0 false reports in the next 3 runs (not measured as a lesson) |
| Coding without shortcuts | skill `worker-coding` | shortcuts seen in linked-file work | 0 shortcuts in 7 results after |
| Only a tool result is a refusal; quote it word for word; stop for other reasons with PARTIAL | skill `worker-refusals`, SWARM.md | 3 of 12 invented refusals | not measured yet |
| Database, SQL, async, container and spec-drafting traps (from the failures of one 85-job project) | skill `worker-coding` | 13 of 33 rows needed a controller fix to database tests | not measured yet; with the test database these become checks the worker runs |
| Think in written stages: a short Plan before the first edit, results to disk as each part is done, one Check (skill `worker-deep-thinking`, `THINKING.md` in ALLOWED PATHS) | every brief, SWARM.md | length stops (a long silent think used the output cap, nothing written) | not yet measured as a lesson; the controller reads `THINKING.md` for a missing Plan or Check, a Plan written after the work, or notes that contradict the result |
| Worker quality contract: requirements, side-effect scope and evidence-grounded claims (skill `worker-quality`) | SWARM.md, every brief | no baseline; the rules come from reviewing worker output | not measured; one measured fact: a standing "load this skill" line alone was not reliably followed (next row) |
| Report PARTIAL, never bend right code to fit an expected value that looks wrong | skill `worker-coding` | a coder bent correct code to a wrong expected value and said so only in the report | not yet measured |
| Always-loaded text is not reliably followed: name every skill in the brief and verify its skill-tool event | brief SKILLS TO LOAD | three calls with a standing "load this skill" line showed no recorded load | measured by reading the skill-tool events, not as a count |

How to write and measure a lesson: `teaching_swarm_tools.md`.
