#!/bin/sh
# usage: autonomy.sh on|off|status  -- 'on' asks YOU, the person at the terminal, to read Swarm's consent and type yes.
here=$(cd "$(dirname "$0")" && pwd)
conf() { python3 -I -W ignore "$here/kitconf.py" get "$1"; }
url="http://$(conf server.host):$(conf server.port)"
SWARM_SERVER_USERNAME=$(conf server.user); SWARM_SERVER_PASSWORD=$(cat "$here/.password")
export SWARM_SERVER_USERNAME SWARM_SERVER_PASSWORD
cd "$here/../swarm-job" && exec swarm autonomy "${1:-status}" --attach "$url" --dir "$PWD"
