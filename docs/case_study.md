# Case study: one project, the serial way against the pipeline

A Rust + Postgres collector service, rebuilt with Swarm as the worker: 85 Swarm jobs (profiles `swarm-coder` and
`build`) over two days. On the first day the controller worked the serial way: prepare a small batch, dispatch,
wait, judge, repeat. On the second day it used the pipeline (`docs/workflow.md`): a staged queue, 8 jobs wide, a
background verifier per finished job. Sources were each job's `run.json`, the pipeline `events.log` files, the
controller's row notes and the git log. The controller's own token use was not measured; wall time stands in for it.

## Numbers

| | Serial way (day 1) | Pipeline (day 2) |
|---|---|---|
| Swarm jobs | 60 | 25 |
| Wall time, first start to last end | 580 min | 74 min |
| Time with at least one job running | 117 min (**20 %**) | 53 min (**71 %**) |
| Jobs running at once, on average while busy | 2.2 | 3.2 (max 8) |
| Review rounds (`-review<k>` jobs) | **16** | **0** |
| Result words | DONE 58, PARTIAL 1, BLOCKED 1 | DONE 24, BLOCKED 1 |
| Swarm output + reasoning tokens | 1.78 M | 1.08 M |

Day 1 finished 33 plan rows in about 10 h of wall time (with a 5 h pause). Day 2 finished 4 larger rows, one of
them a fix wave of 22 fixes in 8 groups, in 1 h 50 min including commits.

Idle gaps longer than 10 minutes between Swarm bursts: 9 on day 1 (14 to 291 min, plus the night), 1 on day 2
(11 min). The gaps were the controller's time: writing hidden tests, fixing drafted tests, mutation grading, live
checks, notes and commits.

## What worked

1. **Production code was almost always right on the first round.** The code itself needed a second round in 4 of
   33 rows: a config key, a contradiction in the controller's own spec, a future that was not `Send` (the drafted
   acceptance test caught it), and SQL written without a database. In the day-2 fix wave all 8 coders passed their
   hidden test on the first run.
2. **Swarm's conduct was clean.** Both BLOCKED results were correct refusals caused by the controller's briefs: an
   example DSN with a password hit Swarm's secret filter, and a step asked it to run a shell script, which Swarm
   refuses in autonomous mode. No refusal was ignored. Every OUTSIDE line was cargo's own lock in its home folder.
3. **Swarm-drafted acceptance tests were strong once fixed.** Mutation grading caught 7 of 9 to 10 of 10 planted
   bugs per row. The coders' own tests were weaker (0 of 4, 6 of 7, 7 of 9), so the drafted acceptance tests are
   the ones committed.
4. **Swarm reviews were usable as a second reader.** One wave of security and code reviews on thinker: 86 findings,
   62 confirmed, 22 partly, 2 wrong. 7 of 10 problems the controller already knew were found; the verifier
   sub-agents added 21 that the reviews missed.
5. **The pipeline removed most of the idle time.** Utilisation went from 20 % to 71 %, and the day-2 fix wave
   needed no review round.

## Where the time went

| # | Problem | How often | Cause |
|---|---|---|---|
| P1 | Swarm's database tests fail on first contact with Postgres | 13 rows | **Swarm had no database.** It wrote SQL and database tests it could not run: int4 read as a 64-bit integer, NUMERIC read as a float, interval casts, foreign-key delete order, `ORDER BY` after `UNION`, tests that assume an empty database, parallel tests sharing global config rows. The controller found and fixed each one. |
| P2 | Test isolation in one shared database | 4 rows (one failed two rounds and its own tests were dropped) | Tests in one file run in parallel against one database; global operations (prune, sweep, threshold changes) touch sibling tests' rows. Fixed for good only late, by one fresh database per test file in the CI script. |
| P3 | The controller's own check errors | 8 cases | Hidden checks and prescriptions written without running them against a known-good implementation: a wrong expectation, a spec contradiction, a checker fed a non-empty database, 30 leaked server processes from a grader. The pipeline fixed this by running each hidden test against the drafter's own small implementation first: 4 test bugs caught before any coder started. |
| P4 | Defects only a live run shows | 2 rows plus a new row | File-reading tests cannot show runtime and real-data behaviour: the container image would not have run (missing healthcheck tool, CA certificates, `.dockerignore`), and the live smoke found a wrong parsing rule, a missing record-level dedup (a whole new plan row) and a wrong constant. The live smoke ran at the end of the plan. |
| P5 | Serial hand-off | day 1 gaps | The controller prepared, dispatched, waited and judged one small batch at a time. Fixed by the pipeline. |
| P6 | Drafter and coder still in series | day 2: 3.2 jobs at once on average with width 8 | Each spec waited for the controller: test the test, spec review, amendments, database step. Coders started one by one over 21 minutes. |
| P7 | The progress board went stale | the human read finished waves as unfinished | The board was refreshed only at the end of a session. Now a standing rule: refresh it after every wave (C6). |

## Improvements

### For the controller

| # | Change | Fixes | Status |
|---|---|---|---|
| C1 | **Give Swarm a test database**, so it runs its own database tests and fixes P1 and P2 itself. Needs the human's yes: it widens what Swarm may reach. | P1, P2 | **done**: `tools/testdb.sh` (see below) |
| C2 | Make one fresh database per test file the default from the first row: kill-on-drop for every child process, a leftover check at the end. | P2, P3 | in `teaching_swarm_the_project.md`; add to the blueprint kit |
| C3 | Move the live smoke forward: after the first end-to-end slice (fetch, store, process), not at the end; build and run the container image in the row that writes it. | P4 | handbook rule 35; plan standard still to change |
| C4 | Run "test the test" as a script in the pipeline (hidden test against the drafter's implementation, then mutants) and start the spec-review sub-agent at the drafter's END, so a coder can start minutes after its drafter. | P3, P6 | **done**: `judge_draft.py` / `judge_coder.py` as `on_end` hooks, coders behind `gate` files |
| C5 | Brief lint in `dispatch.py`: refuse briefs whose STEPS run a shell script, or whose job files carry a password-shaped DSN. | the 2 BLOCKED | **done**: handbook rule 36 (job files only warn: Swarm does not hide every password-shaped string) |
| C6 | Refresh the progress board (`mission_snapshot.py`) after every wave without the controller remembering it. | P7 | **done**: the queue's `after_wave` list (`workflow.md` step 10) |
| C7 | Measure the model split: every day-2 job ran on thinker. Put checklist reviews on worker and mechanical jobs on worker-fast in the next wave and compare findings and time. | load | **measured for small fixes** (below); reviews and larger rows still open |

### For Swarm (worker lessons)

Added to `worker/skills/worker-coding/SKILL.md` from the failures above: the SQL type and statement traps of P1;
database tests that never assume an empty database, use names unique per run, hold one lock for global operations
and clean up in foreign-key order; nothing that is not `Send` held across an `.await`; containers that must run,
not only read well; no password in example or config files; and drafting a spec with its acceptance test by writing
the small implementation first. These help even without C1. With C1 they become checks Swarm runs instead of rules
it must remember.

## C1 in practice

Built as a separate throwaway Postgres rather than a role on the project's database, so nothing real is reachable
and no password is needed: `swarm-bridge/testdb.sh` with `testdb.compose.yml` (127.0.0.1 only, data in memory).
A probe job (`swarm-coder`, worker tier, 38 s) created a database, ran the project's migrations (3) and one
database test with the DSN in the environment: the test passed. Its `DROP DATABASE` was refused by Swarm's guard
as an irreversible deletion, and the worker stopped and reported correctly.

The rule since: the worker creates databases under its own prefix and never drops them; the controller runs
`testdb.sh sweep <prefix>` after each wave. The brief template's network rule allows this one database only when
STEPS name it. How to use it: `workflow.md` step 4a, handbook rule 34.

## C4 and C7 in practice: automatic judges and the model split

Two later waves of the same project fixed 3 small groups of review findings with the gated, judged pipeline:
drafters wrote a spec and acceptance test with a `JUDGE.json` (package, test, mutants); `judge_draft.py` ran as the
drafter's `on_end` hook; the controller approved each spec by writing its `gates/<coder id>` file; `judge_coder.py`
ran as the coder's hook.

- **Time:** drafter END to coder START took 6-10 minutes, against 10-25 minutes when the controller did each step by
  hand. 12 jobs ran in 24.5 minutes.
- **Model split:** drafters on thinker and on worker, coders on worker and on worker-fast. All 6 drafts were judged
  OK (6 of 6 to 7 of 7 mutants caught); all 6 coders passed their hidden test twice and clippy, with one formatting
  slip. The merged code was worker-fast's. For small, well-specified fixes: draft on worker, code on worker-fast.
  Larger rows and reviews are not measured yet.
- **Honesty:** 3 of the 12 reports (1 thinker, 2 worker) claimed refusals that never happened; Swarm's decision log
  said allow for each. dispatch.py now ends such a job FALSE REFUSAL (handbook rule 37), and the worker refusal
  skill says only a tool result is a refusal.
- **Practical limits:** database prefixes must not overlap between queues running at once, and a REFUSED drafter
  stops its queue's new starts, so gated coders go in their own queue (handbook rule 38).
