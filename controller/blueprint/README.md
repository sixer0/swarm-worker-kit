# Blueprint kit (Swarm rewrites or extends a project plan to a written standard)

Measured on one real project (a Rust workspace, a 39-row plan): one rewrite job, then four targeted edit jobs,
reached a clean plan. Use it as is.

- `STANDARD.md`: the form, copied into the job as an INPUT. For a plan that Swarm will execute, agents are Swarm
  roles and Model is the Swarm tier (thinker / worker / worker-fast (reason)). For a plan another agent runtime
  executes, swap those two rules for that runtime's agent names and model tiers.
- `check_blueprint.py BLUEPRINT REPO_ROOT`: the hidden check (V1-V12, mechanical part). Keep it in the controller's
  scratch space, never in the kit home. It handles escaped `\|` in cells and keys ownership as folder+concern for
  `NEW under X: Y`. Test it on a known-good sample before the first dispatch.
- Give the job a `repo_tree.txt` of the WHOLE repository (tracked plus untracked files, minus build output and
  secrets), not one subfolder: the grounding of EXISTS paths depends on it.

Job plan that reaches a clean result in the fewest rounds:
1. Rewrite job (one file out; plan.md + standard + repo_tree + specs in). Swarm does this well in one pass
   (measured: 31 rows, 20 of 22 checks at once, complete check map, honest UNSURE list).
2. Judge: checker, then read for what it cannot see: verification steps marked :C, check-only steps owning files,
   agents and tiers, shared hot files (lib.rs, main.rs, Cargo.toml, lockfile, compose), steps whose check is only a
   note, rows missing for the real target.
3. Review jobs of at most ~6 rules each, every rule naming the exact steps and values; one rule family per job.
   Prefer a contract step (one writer registers all modules and dependencies) over chaining steps with B edges:
   chaining serialises the plan and creates new clashes when waves shift. (Measured: 4 of 4 exact with 13, 35, 8
   and 28 edits; one job with 9 open rules over 31 rows wrote nothing: NO REPORT at the output limit.)
4. Add missing rows in their own job, with every cell value given, and the Cost line recomputed last.

Note: a worker can read anything the controller's machine exposes to it, so this checker is not secret. It only
tests the public standard; the part that must stay with the controller is the reading for missing rows, wrong
dependencies and false reports. Keep job-specific hidden checks (fresh inputs) in scratch space as before.
