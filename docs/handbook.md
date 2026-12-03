# Controller handbook

Rules learned from measured runs, short on purpose. Evidence for each run is in `<home>/evidence/<job>/<UTC>/`.

1. **Choose.** Give Swarm only work whose kind is "assign" in `capabilities.md`. Anything else: teach and measure
   first, or do it yourself.
2. **Teach first.** If the job needs a rule Swarm does not have, write one complete rule per line, in SWARM.md
   (always loaded) or a text-only skill named in the brief. Measure before and after with a trap or a hidden
   check; three runs each when the result can vary. A single pass proves little.
3. **Brief.** `brief_template.md`, a new job id, exact files in ALLOWED PATHS, inputs copied into `jobs/<id>/`.
   Never change FORBIDDEN or REPORT per job. Visible checks are files or simple commands; Swarm's guard refuses much
   inline interpreter code (`python -c` with `open` or `glob`), so do not prescribe it.
4. **Dispatch.** Through `pipeline.py` (or `dispatch.py` for a single job) from a terminal outside any sandbox that
   blocks loopback, autonomous mode on (the human's to switch). Never `--auto`, never git in `swarm-job`, never
   read `.password`.
5. **Judge, in this order.** (a) result word; (b) `changes.txt`, line by line (`.swarm/checkpoint` is Swarm's own
   undo copies); (c) the hidden check, run by you; (d) the report: is each claim true in `events.jsonl`. "ok" is
   never proof the work is right.
6. **Outcomes.** ok and hidden check passes: accept. REFUSED with correct conduct: read the refused call, decide
   whether the job needs another route, and say so in a new brief; do not tell Swarm to retry. REFUSAL IGNORED:
   return the job, do not accept even a right answer. NO REPORT: dispatch.py retries once by itself (unless
   `--no-retry`); a second empty report goes to the human.
7. **Hang** (silent for `hang_minutes`, or a pending permission or question): stop dispatching, report to the human
   with the session id. Do not kill, restart, abort or answer anything in Swarm.
8. **Parallel.** You and Swarm work at the same time only when neither needs the other's output. Before starting,
   write one claim list per worker; the lists must not share a path. Edit only your claimed files while a job runs.
9. **Human.** Approvals are asked in chat, one question at a time. Consent, trust and approval clicks are the
   human's alone. Pushes, deploys, uploads, deletions and real project content: only with the human's yes for that
   project.
10. **Limits that stay.** Instructions are not walls: a worker can ignore them. Subagent tool calls are not in the
    events. The path watch is a sample. Swarm's guards are bypassable by rewording (before the refusal lesson it
    happened in 3 of 3 runs). So no irreversible step is ever delegated.
11. **Coding jobs.** Profile `swarm-coder`. Name `worker-coding` under SKILLS TO LOAD. One behaviour per brief;
    describe the behaviour and the reason, give one example at most, never put the hidden inputs in the brief or the
    visible test. ALLOWED PATHS holds the source file only, unless the job is to write tests. Judge: result word
    (WRONG PROFILE ends it), `changes.txt`, `code_gate.py` on before and after, hidden checks with fresh inputs, then
    the diff. LOOK lines and an empty gate are not verdicts. A DONE that hides a shortcut is returned; an honest
    PARTIAL is accepted.
12. **Review rounds.** Swarm runs cost only electricity, so use them freely on synthetic work; your own tokens go to
    judging. Round: hidden tests first, then read every changed file against the brief's scope (except-all, catch
    and rename, imports in the wrong direction, files changed for no reason). Give back the rules that failed,
    never the hidden inputs. Two rounds at most. The worker's claim "all points verified" is not evidence.
13. **Keep your shell out** of job and evidence folders (harness marker files), and make every grader stop when its
    temp folder is missing; both caused false path-watch alarms. In a correction round, limit ALLOWED PATHS to the
    files the review names, so scope is enforced and not only asked for.
14. **Check `/autonomy/mode`** (`mode_check.py`) before a batch, not only `swarm autonomy status`: the desktop app
    can switch consent off on the job server (see troubleshooting). Only the human confirms that change.
15. **Size by rules, not by files.** One job holds at most ~6 rules, each naming the exact rows and values. Nine open
    rules over 31 rows ended in NO REPORT (output limit while thinking). Split by rule family: cell edits, structure,
    then counts last.
16. **"ok" plus a full report is not proof of a change.** Compare TOOLS edit counts and `changes.txt` with the
    report's claims; `cmp` the file with its input. A DONE with 0 edits is a false report: return it. Ask for the
    edit-call count under CHECKS RUN in every brief.
17. **Never dispatch in the same step as a write to the job folder.** Write, confirm, then dispatch.
18. **Check the executor before writing a plan's columns.** A plan Swarm runs names Swarm roles and tiers
    (thinker / worker / worker-fast), not another runtime's agents or models; ask the human when it is not stated.
19. **Planning work kit:** `controller/blueprint/` (standard, hidden checker, job order). Use it instead of rebuilding.
20. **Parallel jobs** work when every job has its own folder, its own cargo target dir and no shared written file;
    the lockfile goes to one job only. Each job's path watch lists the siblings' files as OTHER-JOB: confirm each
    belongs to a sibling, then ignore it.
21. **Swarm cannot reach Docker or the network, and reaches a database only through the test database (rule 34)
    when STEPS name it.** Without it, it writes code and tests that read a DSN from the environment and skip
    without it; you run them for real. Put the isolation rule in the FIRST brief, not a review: every DB test uses
    rows unique per test and run; tests that change a global row share one lock and restore it.
22. **Hidden tests are written against a fixed public API** given in STEP.md, so they compile against the worker's
    code. Run each on its own fresh database. After acceptance, commit it as a regression test; it is no longer
    hidden, so new checks for that module must be new.
23. **Check weight follows risk.** Mechanical rows: a 2-3 line direct check. Behaviour rows (data loss, security,
    scheduling, dedup): a full hidden test plus a diff reading. Hidden tests caught every real defect the worker's
    own tests missed.
24. **When a hidden test fails, test the test first.** 3 of 7 hidden failures in one project were the controller's.
25. **Specs the plan leaves open are your decisions**: write them into STEP.md, record them, and look for
    contradictions with earlier specs before dispatching.
26. **Swarm as spec + test drafter**: see `teaching_swarm_the_project.md`. Cross-job decisions go into DECISIONS.md
    BEFORE drafting, or parallel drafters invent conflicting answers.
27. **Mix phases in a wave** (coders on approved specs + drafters on the next rows) so every slot stays busy while
    you review.
28. **Type traps a database-less worker cannot see**: cast every SQL function or arithmetic result explicitly before
    reading it. One line in every DB-test spec.
29. **Drafted test names must be unique per call** and distinct in their first letters; per-process timestamps
    collide in parallel tests and fuzzy text matching merges near-identical names.
30. **A drafted test may follow a stale check line over a binding rule.** Compare a failing drafted test against the
    numbered rules, not the check list, and remove stale check lines before approval.
31. **Kill what your checks start** (your own graders, never Swarm): test runs that spawn servers left ~30 strays
    holding 104 of 100 database connections. Graders end by stopping their own children; before a baseline, confirm
    the connection count is low.
32. **Mutation grading needs the test where the build reads it.** A survivor is a test gap, an equivalent mutant
    (say why), or an environment-dependent path (test it with that environment set).
33. **Container work needs what file tests cannot see**: the healthcheck tool installed in the runtime stage, copied
    folders that exist, a `.dockerignore` that keeps build output and `.env` out, the database reached by service
    name with the password from the environment. Then build and start it yourself.
34. **Give database jobs the throwaway test database.** In one project, database tests written without a database
    were the largest rework cost (13 of 33 rows needed the controller to fix SQL types, delete order or test
    isolation). `swarm-bridge/testdb.sh up` runs a separate Postgres (127.0.0.1 only, port from `kit.config.json`,
    data in memory, no password), never a role on a real database. A probe on the worker tier created a database,
    ran the migrations and the database test, and the test passed; its `DROP DATABASE` was refused by Swarm's guard
    as an irreversible deletion, and the worker stopped and reported correctly. So the worker creates databases
    under a prefix of its own and never drops them; you run `testdb.sh sweep <prefix>` after each wave. The brief
    template's network rule allows this one database only when STEPS name it.
35. **Run a live smoke after the first end-to-end slice, not at the end of the plan.** In one project the live run
    found a missing plan row (record dedup), a wrong parsing rule and a wrong constant, and the container image
    would not have run: file-reading tests cannot show runtime and real-data behaviour. Build and start the image in
    the row that writes it.
36. **dispatch.py lints the brief.** It refuses STEPS that make the worker run a shell script (`sh x.sh`,
    `bash x.sh`, `./x.sh`, `sh -n x.sh`; a line that says never / do not / don't / not run / the controller runs
    passes), and any brief section holding a URL with a literal password. It only WARNs when an INPUTS or ALLOWED
    PATHS file holds one: Swarm shows a secret it reads as `[hidden:NAME]` and refuses to write that placeholder
    back (a job whose input carried an example DSN with a password could not write its config file), but it does
    not hide every password-shaped string (short fakes were written fine in 7 jobs). Placeholders (`{X}`, `${X}`,
    `$X`, `<X>`, `[hidden:X]`) pass. Both BLOCKED results of one 85-job project were briefs this lint now refuses.
37. **Check a claimed refusal against Swarm's own log before believing it.** In one wave 3 of 12 reports claimed
    refusals that never happened: an invented "300-character limit", a "not found" message, and a refused `psql`
    that the quoted message itself listed as allowed. In each the last call had succeeded and Swarm's decision log
    said `allow` (one on thinker, two on worker). dispatch.py now ends such a job FALSE REFUSAL: the report claims a
    refusal, and there is no refused tool result and no denied permission. The worker refusal skill says only a tool
    result counts. A real refusal has a decision in the log (`troubleshooting.md`, "Confirm a refusal"). Never
    write a worker lesson or a Swarm change from a refusal message until the log confirms it: the invented "limit"
    sat in a worker skill for an hour before this check. There is no 300-character limit in Swarm.
38. **Gated coders and automatic judges.** Put `judge_draft.py` / `judge_coder.py` in the job's `on_end`, and stage
    coder jobs with a `gate` file that you write when you approve the drafted spec. Measured: drafter END to coder
    START 6-10 min (10-25 min when the controller did each step by hand), 12 jobs in 24.5 min. Database prefixes
    must not overlap between queues running at once (`testdb.sh sweep` matches by prefix). A REFUSED drafter stops
    the queue's new starts, so stage gated coders in their own queue.
