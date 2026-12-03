#!/bin/sh
# usage: run_job.sh [swarm run options] -- used by dispatch.py; sends the brief (stdin) to the job server, in swarm-job.
here=$(cd "$(dirname "$0")" && pwd)
conf() { python3 -I -W ignore "$here/kitconf.py" get "$1"; }
url="http://$(conf server.host):$(conf server.port)"
SWARM_SERVER_USERNAME=$(conf server.user); SWARM_SERVER_PASSWORD=$(cat "$here/.password")
export SWARM_SERVER_USERNAME SWARM_SERVER_PASSWORD
cd "$here/../swarm-job" && exec swarm run --attach "$url" --dir "$PWD" "$@"
