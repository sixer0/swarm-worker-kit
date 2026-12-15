# Workflow: side by side, pipeline, acceptance, merge

The default is the pipeline: stage a whole queue, keep 8-12 Swarm jobs in flight, let Swarm run each row's check job,
verify and quality-check each finished row yourself while the others run, and do small fixes yourself instead of
sending them through Swarm.

## 0. One acceptance path, three separate calls

**Acceptance.** Every row's check job is Swarm's. Then the controller verifies and quality-checks before acceptance:
the result word and `changes.txt`, its own hidden checks on a copy, a reading of the whole diff against the brief, the
check job's findings each tested against the code, the worker's `THINKING.md` against its result, and a quality
review of the work itself. A reading sub-agent (section 4) is the controller's instrument for the testing of
findings; its report is evidence, not a second acceptance step and not a replacement for the check job. There is no
separate "verifier per job" path: acceptance is the controller's alone.

**Draft, work and check are separate calls.** Per row: a draft job (spec and visible acceptance plan), then a coder
job, then a check job, and a fix job if the check finds something. Each has its own job id, brief and session; one
brief never asks for two of these stages. The controller stages each call from the previous call's output and runs
only what Swarm cannot (containers, a browser, hidden tests).

**Brief gate.** Before any dispatch: `python3 -I controller/brief_review.py briefs/<id>.md ...` over the wave, then
read each brief once as the worker would (`prompt_engineering.md`). A result word other than `ok` is read as a brief
defect first.

**Thinking in stages.** Every brief names `worker-deep-thinking` under SKILLS TO LOAD, lists `jobs/<id>/THINKING.md`
in ALLOWED PATHS, and opens STEPS with the template's fixed line: one short Plan before the first edit, each part's
result written to disk as soon as it is done, a Note only when the plan changes, one Check of DONE MEANS at the end.
Small parts are also the cure for length stops (a long silent think that uses the output cap before anything is
written).

## 1. Side-by-side work (controller and worker at once)

The controller and Swarm work at the same time only when neither needs the other's output.

- Before starting, write one claim list per worker (the files each may write). The lists must not share a path.
- The controller edits only its claimed files while a job runs, and never inside `swarm-job/` or `evidence/`:
  the path watch cannot tell the two apart. When the controller works in a repository the path watch also covers,
  list its root in `pipeline/<name>/claims.txt` (one absolute path per line): changes under it are labelled CLAIMED
  and never make CHECK; guard that tree with git instead.
- Never start a job in the same step as a write to its job folder. If the write fails, the job runs on stale input
  and cannot be stopped. Write, confirm, then dispatch.

## 2. Parallel jobs

Measured: 2, 3, 4 and then 8 Swarm jobs at once all worked, when

- every job has its own job folder and no shared written file (the lockfile goes to one job only);
- every Rust job has its own cargo `target-dir` (`.cargo/config.toml` per job);
- the controller reads each job's `changes.txt` knowing that siblings' files appear as OTHER-JOB (dispatch.py
  labels them) and cargo's own cache is ignored.

## 3. The pipeline

1. **Stage the whole queue before starting.** Briefs, job folders, checklists, hidden checks (scratch space, with
   sha256) for every job of the wave, by one prep script. Brief gate, then `dispatch.py --dry-run` on every brief.
   Example: `examples/review-by-checklist/prep.sh`.
2. **Split big reviews by checklist, not by size.** One job per checklist item (security: tokens / grants / DSN /
   politeness to outside sources) or per module (code review), 5-6 questions each, verdict words fixed, every
   finding with `path:line` and an exact quote.
3. **Pick the model per job** (`"model"` in the queue): thinker for drafts, check jobs, code of medium rows and
   review rounds; worker for checklist reviews and inventories, and for small code from an approved spec;
   worker-fast for mechanical jobs with one checkable answer. At most 6 rules per job. Measure before changing a
   default: compare confirmed / wrong counts per model.
4. **Warm build caches.** For a Rust job give `warm_from` (the project's own built `target/`) and a new
   `target_dir`; pipeline.py clones it (`cp -c -R`, an APFS clone on macOS: instant, no extra space; elsewhere
   `cp -R --reflink=auto`) and removes the job's own caches after its END (a `CLEAN` line). Only the workspace crates
   rebuild. Never share one target dir between jobs.
4a. **Test database for database jobs.** `sh swarm-bridge/testdb.sh up` before the wave (a throwaway Postgres on
   127.0.0.1, port from `kit.config.json`, data in memory, no password). Each brief whose job touches SQL names it
   in STEPS with a database prefix of its own (`<job id with _>_`), the migrate command and the DSN variable; the
   worker then creates, migrates and tests on its own databases. Swarm's guard refuses `DROP DATABASE`, so after
   the wave run `sh swarm-bridge/testdb.sh sweep <prefix>` per job (or `testdb.sh down` to drop everything). Your
   own checks still run on the project's real test database.
5. **Start** in a terminal: `cd <home> && python3 -I -W ignore swarm-bridge/pipeline.py queues/<name>.json`.
   Watch `pipeline/<name>/events.log` (`tail -F`, or your harness's monitor tool) for
   `START|END|STOP|BLOCKED|PAUSED|WAIT|DRAINED|WARM|CLEAN|AFTER|GATED|ONEND`. Each END is one finished job.
6. **On each END:** collect the output with a script that never enters `swarm-job` (cp by absolute path; example:
   `examples/review-by-checklist/collect.sh`), check the result word, tool counts and every non-ALLOWED line of
   `changes.txt`, then stage the row's next call (draft, code, check, fix). When the row's check job ends, start
   your verification and quality control (section 0). A draft is reviewed by you (a spec-review sub-agent may read
   it) before the coder is staged. Do not wait for the wave.
6a. **Judge drafts and coders automatically.** Give a drafter job `"on_end": ["python3", "-I",
   "swarm-bridge/judge_draft.py", REPO, PROJECT_DIR, OUT, "{job}", "{evidence}"]`: it runs the drafted acceptance
   test twice on the drafter's own implementation, then each mutant from the drafter's `JUDGE.json` alone, on fresh
   test databases, and writes `OUT/<job>/judge.md` (ONEND ok means VERDICT OK). Give a coder job
   `judge_coder.py REPO PROJECT_DIR OUT HIDDEN_DIR {job} {evidence}`: the hidden test twice, the coder's own test
   twice, then fmt (the coder's files only) and lint. Stage each coder with `"gate": "gates/<coder id>"` and write
   that file when you approve the spec: the coder starts within 3 s. Commands come from a profile
   (`tools/judge_common.py`; Rust built in, others in `kit.config.json` `judge.profiles`), never from the worker's
   `JUDGE.json`. Keep gated coders in their own queue: a stopped queue starts nothing new.
7. **While jobs run**, do the controller-only checks: database tests on your own database, container builds,
   mutation grading on a judge copy. Run a live smoke as soon as the first end-to-end slice works, not at the end
   of the plan (handbook rule 35).
8. **Merge** (review work) with one more background agent: worker findings + reading-agent corrections (the reader
   wins) + the reader's missed items, duplicates merged across jobs, every line re-checked. Spot-check its key claims.
9. **Refill** as soon as work is ready (a coder job after its spec is approved, a fix job after a returned check):
   add jobs to the queue file while pipeline.py runs (re-read every 3 s), or start the next queue.
10. **After every wave, refresh the progress board and sweep the test database.** A stale board reads as
    unfinished work. Put the snapshot command (`mission_snapshot.py`) and `testdb.sh sweep <prefix>` per database
    job in the queue's `after_wave` list (argv lists, no shell): pipeline.py runs them once after DRAINED (also
    after a STOP drain) and logs an `AFTER` line each, so keep `AFTER` in the watch filter. Row notes are still yours
    to write; for an open queue (never DRAINED) run them by hand.
11. **After the wave**, reinstall tools only when nothing runs; record timing, reader counts and hidden-check
    recall in `capabilities.md`.

Built into pipeline.py:
- at most `width` jobs (capped at 16); no new start while the 1-minute load average is above `load_max`;
- `after: [ids]` starts a job only when those ended `ok` (or DONE-CLIENT-STUCK), otherwise BLOCKED; code chains that
  hand a hot file from job to job use gate files instead (handbook rule 48);
- **stop rule:** HANG, WRONG PROFILE, REFUSAL IGNORED, PROVIDER DOWN, an outside change (STOP) or two REFUSED within 15
  minutes stop new starts; a single clean REFUSED (STATUS BLOCKED, no call after it, a clean mode check after it)
  only pauses that job's dependents (`PAUSED`) and the rest of the queue goes on. Running jobs finish; nothing is
  killed. A stopped pipeline does not resume on the same queue file: use a new one;
- `closed: true` ends the pipeline when nothing runs and nothing can start (DRAINED);
- `after_wave` commands run once after DRAINED, each logged as an `AFTER` line, output in `after_wave.log`;
- `gate`: a job starts only once that file (a relative path under `gates/`) exists; GATED once while it waits; a
  gate elsewhere makes the job BLOCKED; a closed queue does not drain while a gated job waits;
- `on_end`: an argv list run in the background after the job's END (`{job}`, `{word}`, `{evidence}` filled in),
  logged as ONEND started / ok / failed; DRAINED waits for running hooks;
- `retry: false` turns off dispatch's one retry of an EMPTY run; `keep_cache: true` keeps the job's caches;
- every per-job check stays in dispatch.py (template, brief lint, consent, outside change, path watch, evidence).

Batching tip for fewer, wider waves: mix phases. Coders on approved specs plus drafters on the next rows keep every
slot busy while the controller reviews.

## 3a. Result words and path-watch labels

The result word comes from what dispatch saw (events, stderr, workspace, path watch), never from the report's claims.
It is never a verdict on the work. The words and what to do are in `troubleshooting.md`; the ones that stop the queue
are in the stop rule above. In `changes.txt`:

| Label | Meaning | Makes CHECK? |
|---|---|---|
| ALLOWED | a path listed in the brief | no |
| SWARM-OWN | Swarm's housekeeping (`.swarm/checkpoint`, `graft/`) | no |
| OTHER-JOB | a sibling job's folder in a parallel run | no |
| ARTIFACT | generated files in the job's own folder (`__pycache__/`, `dist/`, `coverage/`, `*.tsbuildinfo`, a `node_modules` link); never a test or `__snapshots__` file | no |
| NOISE | controller and system paths the watch samples (harness config, tool caches, `.DS_Store`, the kit home's own `missions/`, `logs/`, `gates/`, `queues/`, `briefs/`) | no |
| CLAIMED | under a root in `pipeline/<name>/claims.txt` | no |
| GIT-INTERNAL, OUTSIDE | a change nobody allowed | yes |

Most CHECK runs used to be NOISE and ARTIFACT; since the labels a CHECK is a real signal (handbook rule 47).

## 4. Reading sub-agents (the controller's instrument)

Any parallel sub-agent your harness offers: a Claude Code background subagent, a Codex sub-task, a second model
call with read-only file tools, or another terminal with another agent. Use one to test a check or review job's
findings against the real code, to grade a drafted test, or to merge reports.

- Run on your strongest model. Verification is never downgraded.
- Reads the real repository at the same commit, never the kit home; never opens `.env` or config files with
  secrets.
- Per finding: quote exact? claim true? verdict word right? → CONFIRMED / PARTLY / WRONG / QUOTE-MISSING; then
  unanswered checklist items and at most 3 missed problems, each checked in code.
- Writes one VERIFY.md next to the collected output; final message at most 12 lines.
- Prompts: `controller/verify_review_prompt.md`, `controller/spec_review_prompt.md`.

## 5. Measured numbers (first 8-wide wave)

A Rust workspace project, 8 jobs on thinker: 4 security reviews (one checklist item each), 3 code reviews (one
crate each), 1 spec + test drafter.

- All 8 started within 14 s. The 7 reading jobs ended 2.5-4.6 min after the start (median 169 s), no job slower
  than in the 4-wide batches of the day before (5.5-13 min per batch of 4).
- Each reading sub-agent took 1-2 min and ran while other jobs still worked. The two merged reports were on disk 14
  min after the first start. Load average stayed under 6 on 10 cores.
- At 8+ parallel jobs each `swarm run` client prints a harmless MaxListeners warning (see troubleshooting).

| Job kind | Jobs | Findings | Confirmed | Partly | Wrong | Missed, found by the reader |
|---|---|---|---|---|---|---|
| security review (4 checklists) | 4 | 35 | 25 | 9 | 1 | 12 |
| code review (3 crates) | 3 | 51 | 37 | 13 | 1 | 9 |
| spec + test draft | 1 | hidden test with 10 cases: 2 test bugs (failed on any code) fixed by the controller; then 7 of 8 mutants caught, 10 of 10 after amendments | | | | spec reviewer: 1 design gap |

Wave total: 86 findings, 62 confirmed, 2 wrong. Hidden known items found by the reviews alone: 7 of 10 (2 graded
too mildly), 2 missed. Reviews are second readers only.

The serial way and the pipeline on the same project, side by side: `case_study.md`.

Earlier measured per-job times: 3-8 minutes per finished coding job; review rounds stayed inside their allowed paths.
Over a later few hundred runs, the worker tier lost a job (NO REPORT) 9.2 % of the time against 3.7 % on thinker, and
was faster: code median 5.3 min against 8.8 min.
