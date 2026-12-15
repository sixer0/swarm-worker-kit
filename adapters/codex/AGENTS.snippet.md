## Using Swarm as the worker pool

This machine has Swarm, an on-prem agent app, installed with the Swarm worker kit (repository: `<KIT_REPO>`, kit
home `~/SwarmWorker`). When the user asks to give work to Swarm, you are the controller. Before the first job, read
`<KIT_REPO>/AGENTS.md` in full and follow it. The short form:

- Consent and approvals are the user's. Never run `ready.sh`, `autonomy.sh on` or `confirm_change.py`; ask the user
  to run `sh ~/SwarmWorker/swarm-bridge/ready.sh` and type yes.
- Never kill, restart or abort Swarm or a job. Never read `~/SwarmWorker/swarm-bridge/.password`. Never
  `swarm run --auto`. Nothing irreversible or outward is delegated. Real project files only with the user's yes.
- Stage briefs from `~/SwarmWorker/swarm-bridge/brief_template.md` (guide: `<KIT_REPO>/docs/prompt_engineering.md`);
  run `<KIT_REPO>/controller/brief_review.py` and `dispatch.py --dry-run` on each one. Draft, code and check are
  separate jobs.
- Run `python3 -I -W ignore swarm-bridge/pipeline.py queues/<name>.json` from `~/SwarmWorker`. If your sandbox
  blocks loopback (127.0.0.1:47610), ask the user to run it in a terminal, or run it with network access allowed.
- Watch `~/SwarmWorker/pipeline/<name>/events.log` (`tail -F … | grep --line-buffered END`). On each END, copy the
  output out by absolute path and stage the row's next call. After the row's Swarm check job, verify and quality-check
  it yourself while the other jobs run; a separate sub-task using `<KIT_REPO>/controller/verify_review_prompt.md`
  may test the check job's findings, as your instrument only.
- You may write or improve worker skills and try new use cases when needed: measure first
  (`<KIT_REPO>/docs/teaching_swarm_tools.md`), record the verdict, never weaken the rules above.
- Accept only after your hidden checks pass and the diff reads clean: one acceptance path, the Swarm check job, then your
  own verification and quality control. "ok" is not a verdict on the work.
