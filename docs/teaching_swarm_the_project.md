# Teaching Swarm the project: what goes into a job folder

A worker knows only what is in its job folder, `SWARM.md` and the skills the brief names. It cannot reach Docker or
the network, it reaches a database only through the throwaway test database when STEPS name it, and it cannot ask
you anything mid-job. So the job folder must hold every fact the
job needs, and nothing that lets it pass without doing the work.

## The job folder

`swarm-job/jobs/<job-id>/`, prepared by the controller before the batch starts, never written to while it runs.

| File | What | Why |
|---|---|---|
| a copy of the code (or the part the job reads) | rsync of the project without `target/`, `.git`, `.env`, local config with secrets, editor folders | the worker builds and tests offline in its own copy |
| `STEP.md` | the spec of this one job: the behaviour, the exact public API, numbered rules, the visible checks | hidden tests compile against the API you fix here |
| `DECISIONS.md` | decisions that cross jobs: formats, naming, where data comes from, error policy | parallel jobs otherwise invent conflicting answers |
| schema excerpt (`db-excerpt.md`) | the tables, columns, types and constraints the job touches, copied from the migration | the worker cannot query the real database |
| `CHECKLIST.md` (review jobs) | 5-6 questions, the files to read first, the fixed verdict words | lets a reader check each finding in seconds |
| `EXAMPLE_*` | one or two accepted examples of the same kind (a spec, a test) | style without a long explanation |
| `REVIEW.md` (review rounds) | the broken rules, one reading each | never the hidden inputs |
| `.cargo/config.toml` (Rust) | `target-dir` of its own and `offline = true` | one target dir per job; no network |

ALLOWED PATHS in the brief lists the exact files the job may write (`THINKING.md` always); every other file in the
folder is input. A file in the folder may be older than the tree it will merge into (a draft job's copy, an earlier
round's copy): when the worker rewrites such a file whole, later changes to it are silently deleted. Name the
functions that must stay in the brief (a KEEP line), and read every deleted line of the diff before accepting
(`prompt_engineering.md` T8).

## STEP.md: the spec

Write it so the worker can be judged by tests it never sees.

- **The exact public API**: names, signatures, error types. Hidden tests are written against it before dispatch.
- **Numbered rules**, each with one reading and the exact values ("a record already chunked for its channel, by its
  record id, is not chunked again"). Rules bind; the check list only illustrates. Remove stale check lines before
  approval: a drafted test once followed a stale check line over a binding rule.
- **The reason** for each behaviour in one sentence. Workers that know why make fewer edge mistakes.
- **One example at most.** Never the hidden inputs, never a value the worker could special-case.
- **The test database, for every job that touches SQL** (`docs/workflow.md` step 4a): in STEPS, its address
  (`postgresql://swarm@127.0.0.1:<port>`), a database prefix of the job's own (`<job id with _>_`), the migrate
  command, the name of the DSN variable the tests read, and "run every database test twice; never drop a
  database". The worker then catches the SQL type and isolation faults itself instead of handing them to you.
- **Project rules a worker cannot see from the files**, stated once in the first brief, not in a review:
  - every database test uses rows unique per test and per run; tests that change a global row share one lock and
    restore it;
  - cast every SQL function or arithmetic result explicitly (`::bigint`, `::float8`, `::int`) before reading it
    (`jsonb_array_length` is int4, `EXTRACT` is numeric: in two waves this broke both the coder's and the drafter's
    tests of the same row);
  - test names unique per call and distinct in their first letters (a per-process timestamp suffix gave identical
    keys to parallel tests);
  - code reads its DSN from the environment and skips without it; the controller runs it for real;
  - one fresh database per test file from the first row on, every child process killed on drop, and a leftover
    check at the end of the test script;
  - no password in example or config files, not even a fake one: Swarm's secret filter refuses the write.
- **Decisions the plan leaves open are the controller's**: write them into STEP.md, record them, and check them
  against earlier specs before dispatch.

## Hidden tests: kept out of reach

- Written by the controller against the fixed API in STEP.md, before the first dispatch, in the controller's own
  scratch space. Record their sha256.
- Never in the kit home, never in `swarm-job`, never named in STEP.md or the brief. A worker can read anything on
  the machine its tools reach; "out of reach" means not in any folder the brief or SWARM.md points to.
- Run on a copy of the worker's result, with fresh inputs, on a fresh database when one is involved.
- When a hidden test fails, **test the test first**. In one project 3 of 7 hidden failures were the controller's
  own (a stale database, a wrong expectation, a spec that contradicted an earlier spec).
- After a job is accepted, commit its hidden test as a regression test. From then on it is no longer hidden: new
  checks for that module must be new.
- Check weight follows risk: config rows and toolchain files get a 2-3 line direct check; behaviour with data loss
  or security gets a full hidden test plus a diff reading.

## Swarm as spec and test drafter

A separate drafter job (`swarm-coder`, so it can compile) writes STEP.md and an acceptance test from a plan row,
DECISIONS.md and two style examples, and compiles the test against a throwaway stub. Then the controller:

1. reviews the spec for project rules and invented design (drafters invent to make things testable);
   `controller/spec_review_prompt.md` gives this to a background reading sub-agent;
2. strips every mention of the acceptance test from STEP.md, and checks the coder's folder holds none
   (2 of 4 drafts leaked the test's name);
3. runs the drafted test against the accepted code, and tests the test first when it fails;
4. mutation-grades it: one planted bug per copy of the code, count caught by the drafted test against the coder's
   own tests (measured: 15 of 16 against 14 of 16). Add what it missed. For code outside the package (scripts, SQL),
   tell the mutation script where the test lives, or it may run a stale copy.

The drafter's own small implementation is a free reference implementation: the hidden test must pass on it and
fail on every planted mutant.

## Exact API and rules for review jobs

A review job gets a CHECKLIST.md with fixed verdict words (for example OK / CAUTION / FAIL) and a finding form:

```
## F<n>: <short title>
- checklist item: <number>
- verdict: <one of the verdict words>
- where: <path>:<line>
- quote: `<the exact text of that line, copied, not retyped>`
- why: <one to three sentences>
```

Every checklist item gets at least one section, also when the answer is fine. The exact quote is what lets a
reader confirm or reject a finding in seconds. Split big reviews by checklist item or by module, not by size:
5-6 questions per job. See `examples/review-by-checklist/`.
