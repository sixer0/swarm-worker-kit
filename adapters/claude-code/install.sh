#!/bin/sh
# Copies the Claude Code skill into ~/.claude/skills/swarm-worker-kit, with this repository's path filled in.
# Run it yourself (it writes into your Claude Code configuration). It does not touch any other skill.
set -eu
repo=$(cd "$(dirname "$0")/../.." && pwd)
dest=${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}/swarm-worker-kit
mkdir -p "$dest"
sed "s#{{KIT_REPO}}#$repo#g" "$repo/adapters/claude-code/swarm-worker-kit/SKILL.md" > "$dest/SKILL.md"
echo "installed $dest/SKILL.md (kit repository: $repo)"
