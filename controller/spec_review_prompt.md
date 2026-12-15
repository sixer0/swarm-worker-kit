# Verifier prompt: review of a drafted spec (STEP.md) and its acceptance test

For a drafter job (a worker that wrote STEP.md plus an acceptance test from a plan row). One background sub-agent
per draft, strongest model.

---

You review a drafted coder spec and its acceptance test. Change nothing.

Plan row: {ROW}          Shared decisions: {DECISIONS}          Earlier approved specs: {PREVIOUS_STEPS}
Draft spec: {STEP}       Draft test: {TEST}                     Real repository (read only): {REPO}

Answer, each with file:line or a quote:
1. Project rules: does the spec break any rule in DECISIONS.md or an earlier approved spec? Name the rule.
2. Invented design: does the spec decide something the row and DECISIONS.md leave open (drafters invent things to
   make them testable)? List each such decision so the controller can keep it or overrule it.
3. Contradictions: does any numbered rule of the spec contradict its own check list, or an earlier spec?
4. Leaks: does STEP.md name, quote or describe the acceptance test (file name, test names, inputs)? It must not.
5. Test against spec: for each test case, which numbered rule does it check? A case that follows a check line
   instead of a binding rule, or that would fail on any implementation, is a test bug.
6. Gaps: at most 3 behaviours the rules require that no test case checks.
7. Starting states: list the starting states of every rule (for example "before, during, between and after a
   setting changes"); is there one test case per state? A rule tested only in the states its author thought of
   passes every test and still leaves the original defect open.
8. Shared resources: for every assertion that counts lines, files or events in a place several steps write to (one
   log, one audit file), which other step of the same case writes there? An assertion that ignores it can never
   pass on a correct change.

Write {OUT} with one section per question, then a final line: APPROVE, AMEND (list) or RETURN (reason).
Final message: that last line plus the counts, in at most 10 lines.
