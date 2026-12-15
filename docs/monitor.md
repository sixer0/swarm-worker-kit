# The monitor

`bridge.py` is a small read-only web page for the human (and the controller) to watch Swarm jobs.

```bash
python3 -I -W ignore ~/SwarmWorker/swarm-bridge/bridge.py      # its own terminal; open http://127.0.0.1:47611
```

Ports come from `kit.config.json` (`monitor.port`, `server.port`) or `SWARM_MONITOR_PORT` / `SWARM_SERVER_PORT`.

## What it shows

**Jobs page**
- Status tiles: autonomous mode (on, consent, outside change), jobs running, anything waiting for the human
  (permission prompts, questions), last finished job.
- When autonomous mode is not ready, a red banner with the human's one command (`sh …/ready.sh`) and a Copy button.
  It never runs the command.
- A project filter (from `--project`, or the rules in `projects.json` for older runs) and a job filter.
- Per job: the session title (`<task> · <profile> [<job id>]`), result word, tool counts, tokens, changes by mark
  (ALLOWED / OUTSIDE / OTHER-JOB / SWARM-OWN; the full labelled list, with NOISE, CLAIMED and ARTIFACT, is in
  `changes.txt`), OUTSIDE lines, the brief, the timeline with tool calls folded, the final report,
  and Swarm's gate decisions for that session (what was allowed, refused and why).

**Missions page**
- Progress snapshots the controller writes with `mission_snapshot.py` into `<home>/missions/<id>.json`: rows by wave,
  status per row (from `row_<id>.md` notes), the job ids per row, findings.

## Safety

- GET only; a fixed allowlist of paths (`/`, `/app.js`, `/api/state`, `/api/missions`, `/api/session/<id>`,
  `/api/gate/<id>`); everything else is 404 or 501.
- Listens on 127.0.0.1 only and checks the Host header (no DNS rebinding).
- Sessions outside `swarm-job` are not served.
- Strict Content-Security-Policy, no frames, no caching.
- It reads `.password` to talk to the job server and never sends it to the page.
- **Never add a control that gives consent, confirms a change or answers a prompt.** Any local program, the worker
  included, can reach the monitor; Swarm accepts consent only from a person at a terminal.

`check_bridge.sh` checks all of this against a running monitor and prints ALL AS EXPECTED (exit 0) or the lines
that answered when they should not (exit 1). `tests/test_check_bridge.sh` runs it against a stub job server.

`state_check.py` prints a short summary of the monitor's state for a controller without a browser.

## Where Swarm's gate record lives

The Gate tab reads Swarm's per-session record `autonomy/<session>.jsonl` from Swarm's state folder. The kit looks
in `~/Library/Application Support/*/swarm/autonomy`, `~/.local/share/swarm/autonomy` and
`~/.config/swarm/autonomy`; set `gate_dir` in `kit.config.json` if yours is elsewhere. Without it the tab is empty;
everything else works.
