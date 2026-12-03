#!/bin/sh
# FOR THE USER TO RUN: starts `swarm serve` on loopback only, with a fresh random password (mode 0600),
# in the job workspace (<home>/swarm-job). The controller never runs this.
here=$(cd "$(dirname "$0")" && pwd)
conf() { python3 -I -W ignore "$here/kitconf.py" get "$1"; }
host=$(conf server.host); port=$(conf server.port); user=$(conf server.user)
umask 077
openssl rand -hex 24 > "$here/.password"
SWARM_SERVER_USERNAME=$user; SWARM_SERVER_PASSWORD=$(cat "$here/.password")
export SWARM_SERVER_USERNAME SWARM_SERVER_PASSWORD
cd "$here/../swarm-job" && exec swarm serve --hostname "$host" --port "$port"
