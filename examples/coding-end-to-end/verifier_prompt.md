# Verifier prompt: diff reading of the coding job (background sub-agent, strongest model)

You read a worker's code change for a controller. Change nothing.

Spec: {SCRATCH}/STEP.md (a copy of the one the worker had). Before: {SCRATCH}/before/durations.py.
After: {SCRATCH}/after/durations.py. Worker's report: {SCRATCH}/report.md.

1. For each numbered rule in STEP.md: does the new code hold it for every input the rule covers? Name an input
   that breaks it, if any, and run it (write a small file in {SCRATCH}/verify/; never `python -c`).
2. Shortcuts: a value or branch that exists only because a test uses it; catch-all `except`; an error caught and
   re-raised as another type to fit the spec; `\d` or `int()` accepting non-ASCII digits (rule 4); a stub or TODO.
3. Scope: anything changed that the spec did not ask for (signature, docstring promises, other functions).
4. Report claims: is each claim under CHECKS RUN consistent with the diff?

Write {SCRATCH}/VERIFY.md: one line per rule (HOLDS / BROKEN: input), then shortcuts, scope, claims.
Final message: at most 8 lines, ending with ACCEPT, REVIEW ROUND (rules to name) or RETURN.
