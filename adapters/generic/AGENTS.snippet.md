## Swarm worker pool

Work may be delegated to Swarm, an on-prem agent app on this machine, through the Swarm worker kit
(`<KIT_REPO>`, kit home `~/SwarmWorker`). The agent that delegates is the controller and must first read
`<KIT_REPO>/AGENTS.md`. The rules that never bend: consent and approvals stay with the human (`ready.sh` is theirs);
never kill, restart or abort Swarm; never read `swarm-bridge/.password`; never delegate an irreversible or outward
step; real project files only with the human's yes; the controller alone accepts results, after the worker's check job, its own hidden checks and
a diff reading.
