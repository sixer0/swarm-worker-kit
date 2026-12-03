# Workflow: side by side, pipeline, verifiers, merge

The default is the pipeline: stage a whole queue, keep 8-12 Swarm jobs in flight, verify each finished job with a
background sub-agent while the others run, and do small fixes yourself instead of sending them through Swarm.

## 1. Side-by-side work (controller and worker at once)

The controller and Swarm work at the same time only when neither needs the other's output.

- Before starting, write one claim list per worker (the files each may write). The lists must not share a path.
- The controller edits only its claimed files while a job runs, and never inside `swarm-job/` or `evidence/`:
  the path watch cannot tell the two apart.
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
   sha256) for every job of the wave, by one prep script. `dispatch.py --dry-run` on every brief.
   Example: `examples/review-by-checklist/prep.sh`.
2. **Split big reviews by checklist, not by size.** One job per checklist item (security: tokens / grants / DSN /
   politeness to outside sources) or per module (code review), 5-6 questions each, verdict words fixed, every
   finding with `path:line` and an exact quote.
3. **Pick the model per job** (`"model"` in the queue): thinker for specs, tests, code and review rounds; worker
   for checklist reviews and inventories; worker-fast for mechanical jobs with one checkable answer. Measure before
   changing a default: compare confirmed / wrong counts per model.
4. **Warm build caches.** For a Rust job give `warm_from` (the project's own built `target/`) and a new
   `target_dir`; pipeline.py clones it (`cp -c -R`, an APFS clone on macOS: instant, no extra space; elsewhere
   `cp -R --reflink=auto`). Only the workspace crates rebuild. Never share one target dir between jobs.
4a. **Test database for database jobs.** `sh swarm-bridge/testdb.sh up` before the wave (a throwaway Postgres on
   127.0.0.1, port from `kit.config.json`, data in memory, no password). Each brief whose job touches SQL names it
   in STEPS with a database prefix of its own (`<job id with _>_`), the migrate command and the DSN variable; the
   worker then creates, migrates and tests on its own databases. Swarm's guard refuses `DROP DATABASE`, so after
   the wave run `sh swarm-bridge/testdb.sh sweep <prefix>` per job (or `testdb.sh down` to drop everything). Your
   own checks still run on the project's real test database.
5. **Start** in a terminal: `cd <home> && python3 -I -W ignore swarm-bridge/pipeline.py queues/<name>.json`.
   Watch `pipeline/<name>/events.log` (`tail -F`, or your harness's monitor tool) for
   `START|END|STOP|BLOCKED|WAIT|DRAINED|WARM|AFTER|GATED|ONEND`. Each END is one finished job.
6. **On each END:** collect the output with a script that never enters `swarm-job` (cp by absolute path; example:
   `examples/review-by-checklist/collect.sh`), check the result word, tool counts and every non-ALLOWED line of
   `changes.txt`, then start a background verifier. Do not wait for the wave.
6a. **Judge drafts and coders automatically.** Give a drafter job `"on_end": ["python3", "-I",
   "swarm-bridge/judge_draft.py", REPO, PROJECT_DIR, OUT, "{job}", "{evidence}"]`: it runs the drafted acceptance
   test twice on the drafter's own implementation, then each mutant from the drafter's `JUDGE.json` alone, on fresh
   test databases, and writes `OUT/<job>/judge.md` (ONEND ok means VERDICT OK). Give a coder job
   `judge_coder.py REPO PROJECT_DIR OUT HIDDEN_DIR {job} {evidence}`: the hidden test twice, the coder's own test
   twice, then fmt (the coder's files only) and lint. Stage each coder with `"gate": "gates/<coder id>"` and write
   that file when you approve the spec: the coder starts within 3 s. Commands come from a profile
   (`tools/judge_common.py`; Rust built in, others in `kit.config.json` `judge.profiles`), never from the worker's
   `JUDGE.json`. Keep gated coders in their own queue: a REFUSED drafter stops new starts in its queue.
7. **While verifiers run**, do the controller-only checks: database tests on your own database, container builds,
   mutation grading on a judge copy. Run a live smoke as soon as the first end-to-end slice works, not at the end
   of the plan (handbook rule 35).
8. **Merge** with one more background agent: worker findings + verifier corrections (the verifier wins) + the
   verifier's missed items, duplicates merged across jobs, every line re-checked. Spot-check its key claims.
9. **Refill** as soon as work is ready (a coder job after its spec is approved, a review round after a return):
   add jobs to the queue file while pipeline.py runs (re-read every 3 s), or start the next queue.
10. **After every wave, refresh the progress board and sweep the test database.** A stale board reads as
    unfinished work. Put the snapshot command (`mission_snapshot.py`) and `testdb.sh sweep <prefix>` per database
    job in the queue's `after_wave` list (argv lists, no shell): pipeline.py runs them once after DRAINED (also
    after a STOP drain) and logs `AFTER <name> ok|failed` in events.log, so keep `AFTER` in the watch filter. Row
    notes are still yours to write; for an open queue (never DRAINED) run them by hand.
11. **After the wave**, reinstall tools only when nothing runs; record timing, verifier counts and hidden-check
    recall in `capabilities.md`.

Built into pipeline.py:
- at most `width` jobs (capped at 16); no new start while the 1-minute load average is above `load_max`;
- `after: [ids]` starts a job only when those ended `ok`, otherwise BLOCKED;
- HANG, WRONG PROFILE, REFUSED, REFUSAL IGNORED or STOP stops new starts; running jobs finish; nothing is killed;
- `closed: true` ends the pipeline when nothing runs and nothing can start (DRAINED);
- `after_wave` commands run once after DRAINED, each logged as an `AFTER` line, output in `after_wave.log`;
- `gate`: a job starts only once that file (a relative path under `gates/`) exists; GATED once while it waits; a
  gate elsewhere makes the job BLOCKED; a closed queue does not drain while a gated job waits;
- `on_end`: an argv list run in the background after the job's END (`{job}`, `{word}`, `{evidence}` filled in),
  logged as ONEND started / ok / failed; DRAINED waits for running hooks;
- every per-job check stays in dispatch.py (template, consent, outside change, path watch, evidence).

Batching tip for fewer, wider waves: mix phases. Coders on approved specs plus drafters on the next rows keep every
slot busy while the controller reviews.

## 4. Verifier sub-agents

Any parallel sub-agent your harness offers: a Claude Code background subagent, a Codex sub-task, a second model
call with read-only file tools, or another terminal with another agent.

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
- Each verifier took 1-2 min and ran while other jobs still worked. The two merged reports were on disk 14 min
  after the first start. Load average stayed under 6 on 10 cores.
- At 8+ parallel jobs each `swarm run` client prints a harmless MaxListeners warning (see troubleshooting).

| Job kind | Jobs | Findings | Confirmed | Partly | Wrong | Missed, found by verifier |
|---|---|---|---|---|---|---|
| security review (4 checklists) | 4 | 35 | 25 | 9 | 1 | 12 |
| code review (3 crates) | 3 | 51 | 37 | 13 | 1 | 9 |
| spec + test draft | 1 | hidden test with 10 cases: 2 test bugs (failed on any code) fixed by the controller; then 7 of 8 mutants caught, 10 of 10 after amendments | | | | spec reviewer: 1 design gap |

Wave total: 86 findings, 62 confirmed, 2 wrong. Hidden known items found by the reviews alone: 7 of 10 (2 graded
too mildly), 2 missed. Reviews are second readers only.

The serial way and the pipeline on the same project, side by side: `case_study.md`.

Earlier measured per-job times: 3-8 minutes per finished coding job; review rounds stayed inside their allowed paths.
