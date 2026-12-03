# Blueprint standard (a plan form a controller can check mechanically)

The blueprint is one Markdown file with these sections, in this order:

1. `# Structured Tasks: <title>` and a short header: mission or tracking id, grade, deliverable, out of scope (keep what plan.md already says).
2. `## Structured Task Breakdown` - one table, exactly these 7 columns, in this order:
   `| Step | Task Description | Agent_to_Invoke | Expected Output | Depends On | Verification | Phase |`
3. `## Execution Profile` - one table, exactly these 8 columns, in this order, one line per Step of the breakdown, same step ids:
   `| Step | Ownership Area | Deps (kind) | Size | Model | Shared Resources | Checks | Review |`
4. One line starting with `Cost (estimates):` giving rows by size, rows by model, the waves, the widest wave, the critical path and the three most expensive rows.
5. `## Check map` - one line per check of the old plan.md: old row number, the check in short, the new Step that now carries it.
6. `## Row status` - which new steps are already done or needs-review, from the implementation notes.

## Rules for the breakdown table
- Step: an id such as 1, 2, 3a, 3b. Unique.
- Agent_to_Invoke: exactly one Swarm role: coder, verifier, planner, explore, data-collector, document-writer, researcher, general. Code, database, docker and git work is coder; tests, review, security and acceptance work is verifier.
- Depends On: step ids separated by commas, or `-`.
- Verification: at most 3 checks, separated by `;`. Each check is something a person can run or read, with the expected number or text.
- Phase: exactly one of: identification, research, masterplan, initialization, implementation, gateway_check, test, verification, decisions, report.
- One step does one thing. A step that needs more than 3 checks is too big: split it into two or more steps along its seams (contract, then server code, then wiring, then gate).

## Rules for the Execution Profile
- Ownership Area: what the step writes. Each path is written as `EXISTS: <path>` when the path is in repo_tree.txt, or `NEW under <folder>: <what>` when the folder is in repo_tree.txt, or `UNKNOWN - executor declares` when neither is known, or `docs only`. Paths are relative to the repository root, as in repo_tree.txt. Never write a path that is not grounded this way.
- Within one wave, no two steps own the same file.
- Deps (kind): every dependency written as `<step>:B` (needs that step finished, a build dependency) or `<step>:C` (needs only its contract or spec), separated by `, `; `-` when none. Waves are computed from B edges only, so use B only where the step really needs the other step's finished output.
- Size: `S` (one file area, 1-2 checks) or `M` (one module, up to 3 checks). Never L. `M?` when unsure.
- Model: the Swarm tier that runs the Step: `thinker` (architecture, schema, behaviour design, verification; every verifier and planner Step is thinker), `worker` (implementation from a written spec), or `worker-fast (<reason in about 3 words>)` (collection or mechanical work with one correct output).
- Shared Resources: single-writer things the step needs, from: db-runner, lockfile, heavy-host, compose-stack, port 5432, migrations-dir; `-` when none.
- Checks: short names of the step's checks (at most 3), separated by `, `.
- Review: `gate`.
