# Briefing Swarm: prompt engineering for the controller

Swarm is capable, but it is only as good as the brief the controller writes. When a result is off, the first suspect is
the brief, not the worker. Swarm costs electricity; a wasted round costs the controller's judgment and the human's
time.

This page is what about 300 Swarm runs of one large project measured, and what to do about it. A line marked
"hypothesis" is not yet measured. The mechanical half of the review below is `controller/brief_review.py`.

## 1. What the runs showed

| Signal | Cause found | Fix goes in the brief |
|---|---|---|
| Refused write, "Not written ... placeholder" (8 of 14 refused calls) | A test file or STEP text holds a URL password or key. Swarm shows it to the worker as a masked placeholder and refuses any write that would contain it | the cite-by-path:line rule (T1) |
| Refused shell command on Swarm's own state, or "could not tell which files this changes" | A step or a habit reached for `ls` or a shell lookup that touches Swarm's folders, or a command Swarm could not scope | name the read tool for lookups; forbid shell lookups in STEPS (T2) |
| A write to a file named `SKILL.md` refused, job ends BLOCKED | Swarm never writes skills: they are saved only from its settings | never put a `SKILL.md` in ALLOWED PATHS (T3) |
| A refusal whose text says "Continue with the next step" ended a job | The transient hold text "the person who started the session is away" met the template rule "after any refusal make no further call" | known cost, see section 7 |
| FORM FAULT | Report labels out of order | REPORT block copied exactly from the template (T4) |
| Slow jobs (60-100+ minutes) | Too many parts in one job | split by section 5 |
| PARTIAL, CHECK | CHECK is mostly path-watch noise (`docs/handbook.md` rule 47); PARTIAL is usually a size, or an honest "a test passes today by design" | say in DONE MEANS which tests pass today (T5) |
| Check jobs that missed bugs the controller's diff reading caught | The check brief asked "does it meet the rules", not "what breaks when it runs" | the probe list in check briefs (section 6) |

Briefs that went green on the first run share one shape: section 2.

## 2. Anatomy of a brief that works

Write for a reader who has no memory of this conversation, is thorough, takes every sentence literally and cannot
ask.

1. **GOAL.** One to three sentences: the outcome in the world, then the contract ("exactly as STEP_approved.md
   specifies, with every controller fix applied"). Say once what the change is *for*; the worker then resolves small
   ambiguities correctly.
2. **INPUTS.** Every file the job reads, as the path in its own job folder. Nothing it does not need: every extra
   input is attention spent. The spec goes first.
3. **ALLOWED PATHS.** The smallest exact list. `THINKING.md` always. Never a `SKILL.md`. The list is the scope: a path
   missing here is a path the worker reports instead of fixing.
4. **FORBIDDEN and REPORT.** Verbatim from the template (dispatch.py checks them). Job-specific bans go after them,
   each with its reason in a few words ("never edit the red tests: they are the contract").
5. **SKILLS TO LOAD.** `worker-deep-thinking` and `worker-quality` always; `worker-coding` and `worker-refusals` for
   code; `worker-visual-design` for UI.
6. **STEPS in stages**, one stage per numbered line: read, change, check, compare. The first line follows
   `worker-deep-thinking` (the template's fixed line). Part 1 asks for evidence in the thinking file with `path:line`:
   that forces reading before editing and gives the controller something to verify. Name each fix by its id (CF2, CF4
   ...) so worker and controller talk about the same thing. Checks one command per call, in a named order, each with
   its working directory.
7. **DONE MEANS.** Only what can be checked by number, file or command: "23 of 23", "keeps its pass counts", "no
   error in a file this job changed", "THINKING.md holds a Plan written before the first edit". Say which tests pass
   today by design, so PARTIAL is not a surprise.
8. **One stage per brief.** Draft, code, check and fix are separate jobs, each with its own id and brief
   (`docs/workflow.md`).

## 3. Craft rules (each one earned by a run)

- **Show the shape of a good answer.** A format sentence ("CHECK.md has these five sections in order") beats an
  adjective ("thorough").
- **Reasons beat commands.** "Cite it only by path:line, because Swarm refuses a write that holds the masked form" is
  followed on cases the rule did not list.
- **Name the traps this repository has.** Section 4. A trap closed once in a template stays closed for every later job.
- **Put the hard part first and the mechanical part last.** The worker's attention is best at the start; the long
  list of check commands goes at the end.
- **Say what not to touch near what to change.** "Must not change" lists from the spec belong in the brief, not only
  in the input.
- **Give a way out.** `STATUS: PARTIAL` with the failing line is better than a forced pass. Say so.
- **Do not hide a decision in a sentence.** If two readings of a rule exist, the brief states the one the controller
  chose and says it is chosen.

## 4. Trap sentences (copy into the brief when the trap applies)

- **T1, masked secrets** (any job whose inputs include a test or STEP file with a URL password, key or token):
  "Several input files hold secret-looking text that Swarm shows to you in masked form (square bracket, the word
  hidden, a colon, a name, a closing bracket). Never copy such a line, or the masked form, into any file you write,
  THINKING.md and CHECK.md included: Swarm refuses the write. Cite it only by path:line and the words the masked
  password. In a test, build it from its parts at run time."
- **T2, lookups**: "Look at files with the read, glob and grep tools, never with a shell command. Never run a shell
  command that touches Swarm's own folders or settings."
- **T3, skills**: do not ask for a `SKILL.md` edit. Ask for the change as a file with another name and install it
  yourself.
- **T4, report order**: paste the REPORT block from the template without rewording. Do not summarise it.
- **T5, tests that pass today**: list them by name under DONE MEANS ("the start-guard cases pass before the change by
  design; keep them").
- **T6, size**: "One job holds at most 6 rules." More means more jobs.
- **T7, evaluation-time and format bugs** (section 6) in check briefs.
- **T8, a file in the job folder is older than the tree it will merge into.** A code or review job is cloned at a
  base, but a worker may start from a draft job's or an earlier round's copy of a file, which is older than that
  base. When it rewrites such a file as a whole, every change made to the file since is silently deleted. Rules: (1)
  the brief names the file's existing functions that must stay (a "KEEP" line with names) whenever a follow-up
  changed the file after the draft; (2) at merge, read every deleted line of the diff (`git show <commit> -- <file>
  | grep '^-'`) before accepting; (3) in the hidden check, run the existing tests of the neighbouring modules, and
  treat a failing old test as the worker's regression until the code proves otherwise.
- **T9, a rule with several starting states is tested only in the states its author thought of.** A rule such as
  "while a setting applies, a later load takes the copy" has four starting states (the folder is first read before,
  during, between or after the setting). A draft whose red tests cover only "during" lets a coder write a gate that
  fails the other three; every test passes, and the original hole stays open. Before approving a draft, list the
  starting states of every rule in the spec and require one case per state; write the hidden check the same way.
- **T10, a red fixture counts only what it owns.** A test that counts lines, files or events in a shared place (one
  audit file, one log) must filter to the entries of the case's own action, because the setup of the same case writes
  its own lines there. A fixture that expects "exactly one line" in a shared file can never pass for a correct
  change. For every assertion on a shared resource ask which other step of the case writes to it, and for each
  refusal case through which existing path the refusal arises, so the worker is not forced to change code the spec
  does not name.
- **T11, STEPS text is read by Swarm's own guard.** dispatch.py refuses a brief whose STEPS hold a command Swarm
  refuses in autonomous mode: inline interpreter code (`python -c`, `node -e`), a package-runner script word, a
  shell redirect into a file, `cp` into a temp folder, shell `grep`/`sed`/`awk`, or a shell script. It does so even
  when the text is only test input the worker should type into a test. The refusal comes after the job folder was
  made, so every retry needs a new job id. Spell such strings in a test with a constant (build the command from
  parts), and name the runner in words. A staged job whose gate is not met is never queued "for later": the pipeline
  starts it at once.

## 5. Size rules

A job over 60 minutes is a brief that carries too much. Split when any of these holds: more than 6 rules, more than 8
ALLOWED files, more than 9 STEPS lines, or two hot files with their own chains. Split along the contract: one part
writes the types and the guard, the next wires it. A spec for a medium row is drafted in two or more jobs (a
skeleton, then drilldowns), never in one: long spec drafts stopped on length at about 120k reasoning tokens on the
thinker tier and at about 32k on the worker tier. `brief_review.py` warns on the counts.

## 6. Check-job briefs

The check job is Swarm's; acceptance is the controller's. A check brief that only asks "is each rule met?" returns
ACCEPT on code that fails at run time. Add to every check brief:

- "You did not write this code." and one VERDICT line, `ACCEPT` or `RETURN`.
- One table row per rule with `path:line` evidence, then the diff read hunk by hunk: a changed line no rule asks for,
  a value that only serves a test, a weakened assertion, a catch-all, a stub, anything the spec says must not change.
- **Probes for what past checks missed** (hypothesis that these are the right three): (a) anything evaluated at load
  time that should be evaluated per call or per event; (b) a value that is correct in memory but wrong when
  serialised (JSON, text format, escaping, a field order); (c) state that must update reactively but is read once.
- Findings numbered `F-<row>-<n>` with severity and the exact change to make, so the fix brief can quote them.
- Give a check every file a rule depends on: a check knows only its inputs, and a missing file produced a wrong
  BROKEN verdict.

## 7. Known cost

The transient refusal "This call did not run because the person who started the session is away. Continue with the
next step." ends a job through the template rule "after any refusal make no further call". Option: leave the rule
(safe; the cost is one job per transient hold) or let the brief say that when the refusal text itself says to
continue, the worker skips only that call and goes on with the next STEPS line, never retrying the refused call in
another form. The FORBIDDEN block is checked byte for byte by dispatch.py, so changing it is a decision for the
person who owns the kit.

## 8. Before every dispatch

1. Run `python3 -I controller/brief_review.py <brief>...` over every brief of the wave. FAIL means do not dispatch;
   WARN means decide and note why. Then `dispatch.py --dry-run` on each (the form and Swarm's guard).
2. Read each brief once as the worker would. Ask: could a careful reader with only this page and these files produce
   DONE MEANS? Is there a sentence a literal reader would misread? Does any step ask for something Swarm refuses
   (section 1)?
3. For a re-staged job (a new id after a lost run), read the brief again; an id swap alone is not trusted.
   `brief_review.py` flags a stale job id.
4. After the run, a result word other than `ok` is read as a brief defect first: FORM FAULT, T4; FALSE REFUSAL, read
   the refused message and the decision log; PARTIAL, section 5; a returned check, section 6. Put the fix into the
   template or this page so the next brief starts better.
