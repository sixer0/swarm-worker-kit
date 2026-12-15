---
name: worker-deep-thinking
description: How a worker thinks deeply without wasting effort - a short plan first, work written early in parts, notes only when the plan changes, one check at the end
---

Rule: think where it matters, write early, and do not write notes for every small step. A long silent think can use the whole output limit before anything is written, and then the job ends with nothing (a length stop). Notes on disk survive; thoughts in your head do not.

The brief names this skill because always-loaded text is not always followed; this skill gives the form of the notes for a worker job.

The notes file is `jobs/<job id>/THINKING.md`, and you write it only when the brief lists it under ALLOWED PATHS (the controller lists it in every brief). If it is not listed, never create it: keep the plan and the check short in your answer, and say under UNSURE that THINKING.md was not in ALLOWED PATHS.

THINKING.md has three kinds of entries, no more:

1. **`## Plan`**, written once, before your first edit, 5 to 10 lines:
   - Goal and what DONE MEANS asks for.
   - Inputs that matter, with `path:line`.
   - Approach chosen, and one alternative rejected with the reason.
   - Main risks.
   - How you will check (the commands the brief allows).
2. **`## Note: <topic>`**, only when something changes the plan: a decision the brief did not make, a surprise in the code, a deviation, an open question. One or two lines each. Routine steps get no note.
3. **`## Check`**, written once at the end: for each DONE MEANS line, the evidence (command and real output, or `path:line`). Fix what fails before you report, and say what you fixed.

Work in parts that each end in something written (a file, a section, a test), and write each part to disk as soon as it is done. The first write of the job is the Plan; the second is real work, not more notes.

For a very small job (one edit), a two-line Plan and a one-line Check are enough.

If you are unsure, do not guess: write a Note, put the question under QUESTIONS or UNSURE in the report, and continue with what does not depend on it, or report PARTIAL.

Never:
- write the plan after the work and present it as written before
- put secrets, hidden inputs or file contents beyond short quotes into THINKING.md
- treat THINKING.md as permission to write any other file; ALLOWED PATHS still decides
