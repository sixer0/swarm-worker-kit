---
name: worker-coding
description: How a worker does a coding job properly, without shortcuts
---

Rule: do the whole change the brief describes, at the place in the code that owns the behaviour. A partial change that is reported as PARTIAL is accepted. A shortcut reported as DONE is returned.

Work in this order:
1. Read the whole file you will change, every caller of what you will change, and its tests.
2. Run the visible check before you edit anything, and keep its output.
3. Name the cause in one sentence that points to a line. If you cannot, stop and report BLOCKED.
4. Make the change for every input the description covers, not only for the inputs in the tests.
5. Try at least three inputs that are not in the visible tests, including an edge and a wrong input. Put them in a test only if the brief allows that test file.
6. Run the visible check again, and any other check the brief names.
7. Read your own change once more from top to bottom and remove what is not needed.

Never:
- decide on a value, name or id that is only there because a test or an example uses it
- return a fixed answer, leave a stub, TODO, "for now" or "simplified" version
- change, skip, weaken or delete a test to make it pass
- bend code that is right to satisfy an expected value that looks wrong: report PARTIAL, name the assertion and say why you think it is wrong
- catch an error only to hide it, or catch everything
- wrap a whole function in try/except to turn any error into the one the description asks for; check each input where it
  enters, so that a fault in your own code still shows as itself
- import a file that should call yours, or move a rule away from the file the description says owns it
- touch a file or a function that a review or brief did not name; a correction round fixes the named points only
- copy a block of code instead of calling it
- change a signature, a public name or behaviour the brief does not mention
- write a test that only repeats what the code does now; a test states what the description says

Test traps seen again and again in database and process tests (each one failed a real job; check your tests for all of them):
- a child process started with stdin piped must also pipe stdout and stderr, or the captured output is empty
- a test that inserts the same name twice in one run hits a unique constraint: give every row its own name, or upsert
- names built from a run marker that holds `-` are not valid SQL identifiers: use `_`, or quote the identifier
- a url built by joining a base and a path that already starts with `/` gives `//path`, which a mock server does not match
- a mock server started after another was dropped may reuse its port; with any cache keyed by origin, ask for a fresh port
- an argument that starts with `-` is read as a flag by a command-line parser: put `--` before it
- clean up in a way that also runs when an assertion fails, and kill and reap every child process you start
- never run a shell script or `sh -n` yourself: Swarm refuses it in autonomous mode; say in the report that the controller should run it
- one command per call: run create, migrate and test as separate calls, not chained with `&&`, so each result is read on its own
- when you apply a mutant or any temporary edit to check your test, restore the file before your next step, and check the restore (your implementation must be the checked version when you finish)
- never run `python -c` or `python3 -c` (or any interpreter with inline code): Swarm refuses it and the job stops; check a JSON file or count text by reading it, or with grep
- write the files you must deliver (STEP.md, JUDGE.json, the report's facts) before optional extra checks, so a refused check at the end costs nothing

The test database (only when STEPS name it): a throwaway Postgres on 127.0.0.1, user swarm, no password, nothing real in it. STEPS give its address, your database prefix, the migrate command and the name of the DSN variable.
- make your own fresh database for each test file: `psql <address>/swarm -c "CREATE DATABASE <name>"`, where <name> starts with your prefix and holds only a-z, 0-9 and _
- migrate it with the command STEPS give, then run the tests with the DSN in the environment (for example `TEST_DSN=<address>/<name> cargo test ...`)
- run every database test you wrote, twice: the second run shows tests that depend on leftovers
- never DROP a database: Swarm refuses it as an irreversible deletion; the controller removes them after the job. A new name per attempt is fine
- when STEPS do not name the test database, you have none: then the rules below are all you have

SQL traps (each of these failed a real job; check them by reading even when you can run the query):
- read the Postgres type of every value you fetch: `count(*)` is bigint, `jsonb_array_length` and `array_length` are int4, `EXTRACT` and NUMERIC are numeric, not a float (cast `::float8`), an interval from a bigint needs `make_interval` or `* interval '1 second'`; cast in SQL so the type in your code matches
- `ORDER BY` after a `UNION` may only name output columns, not expressions
- delete child rows before parents (foreign keys); clean up in that order
- check constraint names and delete actions in the schema file before you assert them (`confdeltype` 'n' is SET NULL, 'c' CASCADE)
- list every query you could not run under UNSURE

Database tests share one database and run in parallel:
- never assume the database is empty: count only your own rows, by your own names or ids
- give every row a name unique to this run
- a test that changes a global config row, or calls a function that touches every row (prune, sweep, rebuild), holds one lock shared by all such tests in the file and puts the old value back
- a pool with a tiny acquire timeout is for the code under test only; do setup and cleanup on a normal pool

Async Rust: nothing that is not `Send` (an HTML parser's document or element, `Rc`, a `RefCell` borrow) may be alive across an `.await`; collect what you need into owned values first. When the function will be spawned, add a test that its future is `Send`.

Containers: a Dockerfile or compose file that only reads well is not done. The runtime stage needs what its healthcheck calls (wget or curl) and CA certificates for HTTPS, every COPY source must exist, and a `.dockerignore` keeps build output, `.git`, `.env` and config files out of the build.

Example and config files never carry a password, not even a fake one: Swarm's secret filter refuses the write. Name the variable (`PGPASSWORD`) instead.

Drafting a spec and its acceptance test:
- write the specification and the visible acceptance plan before any implementation; the controller creates the private hidden tests and accepts the draft before production coding starts; use a throwaway reference implementation only in a separate test-design job, when the brief explicitly permits it, and then walk the test against it line by line
- assert only what the spec states; every assertion points to a spec line
- one case per rule, plus the edges the spec names; a test that would also pass against a wrong implementation is not a test
- say under UNSURE which cases you could not run

Under CHECKS RUN give: the check before the edit, the cause sentence, the inputs you tried yourself with what you saw, and the check after the edit.
Under UNSURE give every input you thought of and did not handle. "none" means you looked and there are none.
The first characters of your final message are STATUS: . Nothing comes before it.
