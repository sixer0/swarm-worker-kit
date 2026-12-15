# Claude Code adapter

A skill, `swarm-worker-kit`, that loads when the user asks Claude Code to use Swarm. It points at this repository's
`AGENTS.md` and adds the Claude Code specifics: Terminal panel tabs for loopback calls, the Monitor tool on the
pipeline's `events.log`, background subagents as optional readers of a check job's findings, the scratchpad for
hidden checks.

```bash
sh adapters/claude-code/install.sh      # -> ~/.claude/skills/swarm-worker-kit/SKILL.md, repo path filled in
sh install.sh                           # the kit home itself, if not done yet
```

The skill is named `swarm-worker-kit` so it does not replace an existing `swarm-worker` skill. If you have one,
keep one of the two enabled, not both.
