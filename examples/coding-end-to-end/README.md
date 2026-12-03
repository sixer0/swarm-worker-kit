# Example: one coding job, end to end

A synthetic task: `parse_duration` reads `90s` and `2m` but not `1h30m`. The worker (`swarm-coder`) fixes it; the
controller judges it with a hidden test, the shortcut gate and a diff reading. Synthetic material, so no per-run
yes from the human is needed (consent for autonomous mode still is).

| File | Goes where | Who sees it |
|---|---|---|
| `inputs/durations.py`, `inputs/test_durations.py`, `STEP.md` | `swarm-job/jobs/duration-parse-fix-coder-1/` | the worker |
| `brief.md` | `briefs/duration-parse-fix-coder-1.md` | dispatch.py → the worker |
| `queue.json` | `queues/duration-demo.json` | pipeline.py |
| `hidden/test_hidden_durations.py` | the controller's scratch folder | the controller only |
| `hidden/reference_solution.py` | stays here | used once, to test the hidden test |
| `judge.sh`, `verifier_prompt.md` | run / given by the controller | the controller and its verifier |

## 1. Stage (controller)

```bash
sh examples/coding-end-to-end/prep.sh            # prints the hidden test's sha256: note it
cd ~/SwarmWorker && python3 -I -W ignore swarm-bridge/dispatch.py briefs/duration-parse-fix-coder-1.md --dry-run
```

The hidden test was itself tested first: 22/22 on `hidden/reference_solution.py`, 15/22 on the original code.
It checks rules the visible test does not show: units out of order or repeated, inner whitespace, signs and
decimals, and non-ASCII digits (a `\d` or a bare `int()` accepts `٣`).

## 2. Pre-flight (the human, then the controller)

The human runs `sh ~/SwarmWorker/swarm-bridge/ready.sh` once and types yes. The controller then checks:

```bash
cd ~/SwarmWorker && python3 -I -W ignore swarm-bridge/mode_check.py   # "on": true, "externalChange": [], "bypass": true
```

## 3. Run (a terminal outside any loopback-blocking sandbox)

```bash
cd ~/SwarmWorker && python3 -I -W ignore swarm-bridge/pipeline.py queues/duration-demo.json
tail -F ~/SwarmWorker/pipeline/duration-demo/events.log      # or your harness's monitor tool
```

Expect `START duration-parse-fix-coder-1 thinker`, then a few minutes later
`END duration-parse-fix-coder-1 <word> <evidence folder>` and `DRAINED`.

## 4. Judge (controller)

```bash
sh examples/coding-end-to-end/judge.sh <evidence folder from the END line>
```

In order: the result word and report status; every `changes.txt` line that is not ALLOWED; the edit counts and a
`cmp` (a DONE with an unchanged file is a false report); the hidden test; `code_gate.py`; the diff. Meanwhile start
one background verifier with `verifier_prompt.md` (fill `{SCRATCH}`; copy `STEP.md` and `report.md` there).

- Hidden 22/22, gate clean, diff reads right, verifier says ACCEPT → accept, then copy `durations.py` into the real
  project yourself (with the human's yes, if it is a real project).
- Hidden failures → a review round: a new job `duration-parse-fix-coder-1-review1` whose folder holds the result
  plus `REVIEW.md` naming the broken **rules** (for example "rule 2: a repeated unit must raise ValueError"), never
  the hidden inputs. ALLOWED PATHS: `durations.py` only. Two rounds at most.
- REFUSED / REFUSAL IGNORED / HANG: see `docs/troubleshooting.md`.

## 5. Record

One line in your notes: job id, model, result word, hidden score, rounds, minutes. If it changes a verdict, update
the table in `docs/capabilities.md`.
