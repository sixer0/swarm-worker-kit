# Swarm worker kit

Use a locally installed **Swarm** (an on-prem multi-agent coding app with the `swarm` CLI) as the worker pool of any
AI harness or frontier model: Claude Code, Codex CLI, Cursor, Gemini CLI, Aider, or a plain API agent with file and
shell tools.

The frontier model is the **controller**: it chooses work, writes briefs, runs 8-12 Swarm jobs at once, lets Swarm
run each row's check job, then verifies and quality-checks every finished row itself, and alone decides what is
accepted. One acceptance path: Swarm's check job, then the controller's own verification and quality control. Swarm is the **worker**: its jobs run on the human's own
hardware, so attempts and review rounds are cheap, and the controller's tokens go to judging. The human keeps every
approval: consent to autonomous mode, real project files, and anything outward or irreversible.

```
 human ── consent (ready.sh), approvals, project yes/no
   │
 controller (any frontier agent)          reads AGENTS.md
   │ stages briefs + job folders + hidden checks (kept out of the worker's reach); brief gate before dispatch
   │ pipeline.py queue.json ──► dispatch.py (one per job) ──► swarm run --attach ──► swarm serve
   │                                 │ brief/template checks, consent check, path watch, evidence
   │ ◄── events.log: END <job> <result word> <evidence>
   │ per row: draft job, coder job, check job (separate calls); then the controller's verification and quality
   │ control (hidden checks, diff reading, the check job's findings tested; a sub-agent may help read)
   └ accept / review round / return; record
 monitor: bridge.py on 127.0.0.1:47611 (read only)
```

The only prerequisite is Swarm, installed and working (`swarm --help` runs, and `swarm models` lists your
provider's models), plus `python3` (3.8+), `curl` and `openssl`.

## 5-minute quick start

1. **Install** the tools, the worker rules and the worker skills into the kit home
   (`$SWARM_WORKER_HOME`, default `~/SwarmWorker`):

   ```bash
   sh install.sh
   ```

   Then open `~/SwarmWorker/kit.config.json` and set the three model ids under `"models"` to the ids
   `swarm models` lists (thinker, worker, worker-fast). Nothing secret goes in that file.

2. **Start the job server** (the human, in its own terminal; it stays running):

   ```bash
   sh ~/SwarmWorker/swarm-bridge/start_swarm.sh
   ```

   It serves on 127.0.0.1:47610 only, in `~/SwarmWorker/swarm-job`, with a fresh random password in
   `swarm-bridge/.password` (mode 0600). No agent ever reads that file.

3. **Consent** (the human, at a terminal; never the agent):

   ```bash
   sh ~/SwarmWorker/swarm-bridge/ready.sh
   ```

   It confirms an outside change to Swarm's state files if there is one, then shows Swarm's own consent text for
   autonomous mode, and you type yes. It prints "Ready" when jobs can run.

4. **First job.** Try the synthetic example (`examples/coding-end-to-end/`):

   ```bash
   sh examples/coding-end-to-end/prep.sh
   cd ~/SwarmWorker && python3 -I -W ignore swarm-bridge/dispatch.py briefs/duration-parse-fix-coder-1.md --dry-run
   cd ~/SwarmWorker && python3 -I -W ignore swarm-bridge/pipeline.py queues/duration-demo.json
   ```

   The last line prints `START` and `END <job> <result word> <evidence folder>`. Then judge it as the example's
   README shows (hidden test, code gate, diff reading).

5. **Monitor** (its own terminal), then open http://127.0.0.1:47611:

   ```bash
   python3 -I -W ignore ~/SwarmWorker/swarm-bridge/bridge.py
   ```

Writing your own briefs: read `docs/prompt_engineering.md` first (brief anatomy, trap sentences, size rules), and run
`python3 -I controller/brief_review.py briefs/<id>.md` before every dispatch.

## Give it to your agent

- Any agent: point it at `AGENTS.md` (copy it into the project, or paste `adapters/generic/system-prompt.md` into
  its system prompt).
- Claude Code: `sh adapters/claude-code/install.sh` installs the skill `swarm-worker-kit` (see its README).
- Codex CLI: add `adapters/codex/AGENTS.snippet.md` to the project's `AGENTS.md`.

## What is in the repository

| Path | What |
|---|---|
| `AGENTS.md` | the controller guide: rules that do not bend, the loop, the pipeline, the acceptance path |
| `install.sh` | installs into the kit home; never touches jobs, evidence, records or `.password` |
| `kit.config.example.json` | server port, monitor port, test database port, model ids per tier, profile labels |
| `tools/` | `dispatch.py`, `pipeline.py`, the monitor (`bridge.py`, `index.html`, `app.js`), the throwaway test database (`testdb.sh`), automatic judges (`judge_draft.py`, `judge_coder.py`), checks and helpers |
| `worker/` | `SWARM.md` (always loaded by Swarm in the workspace) and the worker skills: `worker-deep-thinking`, `worker-quality`, `worker-coding`, `worker-refusals`, `worker-visual-design`, `worker-probe` |
| `controller/` | `brief_review.py` (the pre-dispatch brief gate), reading-agent prompts and the blueprint kit; controller-side only, never installed for the worker |
| `docs/` | capabilities, workflow, prompt engineering (how to write briefs), teaching the worker, teaching the project, monitor, troubleshooting, handbook, a case study |
| `adapters/` | Claude Code skill, Codex and generic snippets |
| `examples/` | a synthetic end-to-end coding job; a review-by-checklist wave |
| `tests/` | offline tests (no Swarm needed): `sh tests/run_all.sh` |

## Extend it

The controller agent is expected to grow the kit: write or sharpen worker skills when jobs keep failing the same
way, and try Swarm on new use cases and scenarios (other kinds of documents, data jobs, other languages, other
Swarm profiles). Each addition is measured before it is trusted (`docs/teaching_swarm_tools.md`) and recorded in
`docs/capabilities.md`; the rules that do not bend stay as they are. See `AGENTS.md` section 4.

## The kit home

| Path | What |
|---|---|
| `swarm-bridge/` | the installed tools, `kit.config.json` is next to it in the home |
| `swarm-job/` | Swarm's workspace and the only folder it works in: `SWARM.md`, `.agents/skills/`, `jobs/<job-id>/` |
| `briefs/` | one brief per job, `<job-id>.md` |
| `queues/`, `pipeline/<name>/` | queue files and the pipeline's `events.log` and per-job logs |
| `evidence/<job-id>/<UTC>/` | per run: brief, events, report, changes, run.json, project |
| `missions/` | optional progress snapshots for the monitor's Missions page |
| `records/` | your own notes on how the worker is used |
| `projects.json` | name rules that give old runs a project in the monitor |

## Tests

```bash
sh tests/run_all.sh
```

Runs without Swarm: the pipeline against a stub dispatcher (width, refill, `after`, STOP, queue edits mid-run),
both examples staged and dry-run, `testdb.sh` against a fake docker and psql, both judges on a tiny project, dispatch.py's result words,
`dispatch.py --dry-run` and its refusals, an install into a temporary home, and `check_bridge.sh` against the real
monitor with a stub job server (this one needs permission to listen on 127.0.0.1).

## Status

Measured on one person's machine with Swarm 1.4 to 1.19 and three local models. The numbers in `docs/` are from
those runs; treat them as a starting point and re-measure on yours.

## Licence

MIT, see `LICENSE`. Swarm itself is not part of this repository and keeps its own licence.
