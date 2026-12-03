#!/bin/sh
# Installs or updates the Swarm worker kit in one home folder: $SWARM_WORKER_HOME, default ~/SwarmWorker.
# Replaced from this repository: the tools (swarm-bridge/), SWARM.md and the worker skills (swarm-job/.agents/skills/).
# Created once and then never overwritten: kit.config.json, projects.json.
# Never touched: jobs, briefs, evidence, records, queues, pipeline logs, missions, and swarm-bridge/.password.
set -eu
repo=$(cd "$(dirname "$0")" && pwd)
home=${SWARM_WORKER_HOME:-$HOME/SwarmWorker}
umask 022
mkdir -p "$home/swarm-bridge" "$home/briefs" "$home/swarm-job/jobs" "$home/swarm-job/.agents/skills" \
         "$home/evidence" "$home/records" "$home/queues" "$home/pipeline" "$home/missions"
for f in "$repo"/tools/*; do                      # plain files only: no caches, never a .password
  case "$(basename "$f")" in .password|__pycache__) continue;; esac
  [ -f "$f" ] && cp "$f" "$home/swarm-bridge/"
done
chmod +x "$home/swarm-bridge/"*.sh
cp "$repo/worker/SWARM.md" "$home/swarm-job/SWARM.md"
for d in "$repo"/worker/skills/*/; do
  n=$(basename "$d"); mkdir -p "$home/swarm-job/.agents/skills/$n"; cp "$d"* "$home/swarm-job/.agents/skills/$n/"
done
[ -f "$home/kit.config.json" ] || cp "$repo/kit.config.example.json" "$home/kit.config.json"
port=$(python3 -I "$home/swarm-bridge/kitconf.py" get testdb.port)   # the example brief carries the configured port
sed "s/<<TESTDB_PORT>>/$port/" "$repo/tools/brief_example.md" > "$home/swarm-bridge/brief_example.md"
[ -f "$home/projects.json" ] || printf '%s\n' '{"rules": [["*", "unsorted"]]}' > "$home/projects.json"
echo "installed in $home"
echo "  tools:     $home/swarm-bridge"
echo "  workspace: $home/swarm-job (Swarm works only here)"
echo "  evidence:  $home/evidence"
echo "  settings:  $home/kit.config.json (set the model ids under \"models\")"
if [ -f "$home/swarm-bridge/.password" ]; then echo "  server password: present (kept)"
else echo "  server password: none yet; start_swarm.sh makes one when you start the server"; fi
