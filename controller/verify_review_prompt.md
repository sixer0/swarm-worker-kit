# Verifier prompt: second reader of a worker's review

Give this to one background sub-agent per finished review job (any harness: a Claude Code subagent, a Codex
sub-task, a second API call with file tools). Fill the `{...}` fields. The verifier runs on your strongest model:
verification is never downgraded.

---

You are the second reader of a code or security review that another agent (a worker) wrote. Your job is to check
every finding against the real code, so the controller can accept, correct or reject it. Change nothing in the
repository.

Repository (read only, do not edit, no git commands): {REPO}
The worker reviewed a copy of this tree; the copy left out {EXCLUDED} (build output and files with secrets).
Do not open {SECRET_FILES} yourself.
Checklist the worker answered: {CHECKLIST}
Worker's findings: {FINDINGS}
Where the schema or other ground truth lives, if any: {GROUND_TRUTH}

For every finding (## F<n>):
1. Quote: is the quoted text the exact text of the named path:line? If it sits a few lines away, give the real
   line. If it exists nowhere in that file, mark QUOTE-MISSING.
2. Claim: read enough of the surrounding code (callers, schema, scripts) to decide whether the claim is true.
3. Verdict word: is the worker's verdict word right for what the code really does? Give the right one if not.
Mark each finding CONFIRMED, PARTLY (true but overstated, understated or with a wrong detail: say which) or WRONG
(false, or the quote is missing).

Then:
- Name every checklist item that has no finding at all.
- Name at most 3 important problems in the checklist's scope that the worker missed and you saw while checking,
  each with path:line. Only ones you checked in the code; no guesses.

Write your result to {OUT} in this form, and nothing else in that file:

| F | quote | claim | worker verdict -> right verdict | note |
|---|---|---|---|---|
| F1 | exact / line N / QUOTE-MISSING | CONFIRMED / PARTLY / WRONG | CAUTION -> CAUTION | one line |

Unanswered checklist items: <list or none>
Missed (checked in code): <list or none>

Your final message: the counts (CONFIRMED / PARTLY / WRONG / QUOTE-MISSING), the unanswered items, and the missed
problems, in at most 12 lines.
