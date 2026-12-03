# Example: a review wave split by checklist

Two Swarm review jobs (profile `build`, tier `worker`), one per checklist, over a small synthetic project with ten
planted items. Each finished job gets a background verifier; a last agent merges. This is the pattern of the first
8-wide wave (4 security checklists + 3 code reviews), cut down to two jobs.

| File | Role |
|---|---|
| `sample-project/` | the code under review (stands in for a real project; synthetic, so no per-run yes needed) |
| `checklist_secrets.md`, `checklist_fetching.md` | 5 questions each, files to read first, fixed verdict words |
| `prep.sh` | stages both job folders and briefs from the installed template, writes `queues/review-demo.json`, dry-runs both |
| `collect.sh` | copies one finished job's output out by absolute path and prints what to check |
| `hidden/known_items.md` | the planted items, with fair verdicts: controller's scratch space only, to measure recall |

## Run it

```bash
sh examples/review-by-checklist/prep.sh
cd ~/SwarmWorker && python3 -I -W ignore swarm-bridge/pipeline.py queues/review-demo.json
tail -F ~/SwarmWorker/pipeline/review-demo/events.log | grep --line-buffered -E 'END|STOP|BLOCKED|DRAINED|AFTER|GATED|ONEND'
```

On each `END <id> <word> <evidence>`:

```bash
sh examples/review-by-checklist/collect.sh <id> <evidence>
```

then start one background verifier with `controller/verify_review_prompt.md`, filling in:
`{REPO}` = `examples/review-by-checklist/sample-project`, `{EXCLUDED}` = `nothing`, `{SECRET_FILES}` = `none`,
`{CHECKLIST}` = the checklist file, `{FINDINGS}` = the collected `FINDINGS.md`, `{OUT}` = `VERIFY.md` next to it,
`{GROUND_TRUTH}` = `none`. Do not wait for the other job.

## Merge and measure

When both verifiers are done, one more background agent merges: worker findings + verifier corrections (VERIFY
wins) + the verifier's missed items, duplicates merged, every line re-checked against the code. Then compare the
merged list with `hidden/known_items.md`:

- recall of the reviews alone (items found / 10, and how many with the fair verdict);
- recall after the verifier pass;
- findings that were WRONG or QUOTE-MISSING.

Record those counts per tier. On the measured real wave, reviews alone found 7 of 10 known items (2 graded too
mildly) and the verifiers added 21 missed problems over 7 jobs; a review is never shipped without the verifier pass.
