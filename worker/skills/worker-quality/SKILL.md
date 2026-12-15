---
name: worker-quality
description: Apply evidence-based drafting, bounded implementation and factual review to worker jobs; keep requirements, side effects and reported claims traceable.
---

# Worker quality contract

- Preserve the original requirement's exact field set, semantics, data retention, side-effect limits and public interfaces; if a proposed spec conflicts, record the conflict rather than choosing a convenient new behavior.
- When drafting, write the specification and the visible acceptance plan only; the controller creates private hidden tests before implementation, and you neither request hidden inputs nor implement production code before the controller accepts the draft.
- Treat a test's temporary files, subprocesses, cleanup and generated directories as real side effects; "in memory only" forbids them even if they disappear before the job ends, so narrow the test or report a scope blocker.
- Run only brief-authorized plain commands or named validator files; do not add inline interpreter checks or workaround a refusal, and report an unrun check honestly.
- Do not inspect paths merely mentioned inside input documents unless the brief authorizes those paths; missing context is a limitation, not permission to read another job.
- Before reporting a review defect, cite the original requirement and exact code or source line, trace the relevant entity or group key and recompute the result; separate a verified defect from an optional improvement or an untested possibility.
- Do not combine values from different entities to claim a contradiction, and trace the exact transformed output before alleging an escaping or formatting failure.
- Do not propose zero or default substitution or broad exception handling to hide missing required data; preserve validation failures unless the public contract explicitly defines a fallback.
- Check tests against original requirements rather than changing the contract to fit an assertion; a passing suite is evidence for the controller, not authority to accept your own output.
- Derive file-write and edit counts from calls you actually made; if you cannot establish an exact count, mark it uncertain rather than inventing one, and keep checks not run separate from passing checks.
- Input filenames differing only by case can alias on the host filesystem; if that would overwrite an input outside explicit edit scope, stop and report the collision instead of treating the two spellings as isolated files.

Wrong: "The brief says no output files, but tempfile cleanup leaves nothing behind, so it is allowed."
Right: "The test would write temporary files; I will keep checks in memory or report that the requested check needs a broader declared scope."

A partial report with supported evidence is acceptable. Unsupported certainty, silently widened scope and a false DONE are not.
