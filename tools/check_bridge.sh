#!/bin/sh
# The monitor's safety checks. Only GETs of known paths answer 200; everything else is refused.
# Exit 0 when every line is as expected, 1 otherwise. Needs bridge.py and the job server running.
here=$(cd "$(dirname "$0")" && pwd)
conf() { python3 -I -W ignore "$here/kitconf.py" get "$1"; }
B=http://127.0.0.1:$(conf monitor.port)
S=http://$(conf server.host):$(conf server.port)
bad=0
c() {  # c NAME WANT curl-args... ; WANT is a code, or "!200" for "anything but 200"
  n=$1; want=$2; shift 2
  got=$(curl --noproxy '*' -s -m 8 -o /dev/null -w '%{http_code}' "$@")
  case "$want" in
    '!200') [ "$got" != 200 ] && [ "$got" != 000 ] && ok=yes || ok=no ;;
    *) [ "$got" = "$want" ] && ok=yes || ok=no ;;
  esac
  [ $ok = yes ] && r=ok || { r=UNEXPECTED; bad=1; }
  printf '%-36s %s (want %s) %s\n' "$n" "$got" "$want" "$r"
}
c "GET state" 200 $B/api/state
c "POST state" '!200' -X POST $B/api/state
c "PUT autonomy" '!200' -X PUT -d '{"on":true}' $B/autonomy/mode
c "other path" '!200' $B/session
c "foreign Host header" '!200' -H 'Host: evil.example' $B/api/state
c "password file" '!200' $B/.password
c "gate of a session not in swarm-job" '!200' $B/api/gate/ses_notmine123
c "gate path trick" '!200' "$B/api/gate/ses_x/../../etc"
c "POST gate" '!200' -X POST $B/api/gate/ses_anything1
c "job server without password" 401 $S/session
c "GET missions" 200 $B/api/missions
c "missions path trick" '!200' "$B/api/missions/../.password"
c "POST missions" '!200' -X POST $B/api/missions
[ $bad = 0 ] && echo "ALL AS EXPECTED" || echo "SOMETHING ANSWERED THAT SHOULD NOT"
exit $bad
