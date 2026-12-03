#!/bin/sh
# FOR THE USER, at a terminal: makes the Swarm job workspace ready in one step.
# 1. If Swarm reports an outside change to its state files, it confirms it (Swarm then reloads its mode file).
# 2. If autonomous mode is not on with consent, it shows Swarm's own consent text and you type yes.
# The controller (any AI agent) never runs this: consent is a person's decision, and Swarm refuses it from an agent's shell anyway.
here=$(cd "$(dirname "$0")" && pwd)
py() { python3 -I -W ignore "$here/$1"; }
state=$(py mode_check.py); rc=$?
if [ $rc -eq 3 ]; then
  echo "Swarm reports an outside change to its state files (usually the Swarm desktop app). Confirming it now."
  py confirm_change.py || { echo "Could not confirm; nothing else was done."; exit 1; }
  state=$(py mode_check.py); rc=$?
elif [ $rc -ne 0 ]; then
  echo "Could not reach the Swarm job server ($state). Is start_swarm.sh running? Nothing was changed."; exit 1
fi
case "$state" in
  *'"on": true'*'"bypass": true'*) echo "Ready: autonomous mode is on with your consent, and there is no outside change. Jobs can run."; exit 0;;
esac
echo "Autonomous mode is not on with consent for the job workspace. Swarm will now show its consent text."
echo
sh "$here/autonomy.sh" on
echo
py mode_check.py | grep -q '"bypass": true' && echo "Ready: jobs can run." || echo "Not ready: autonomous mode is still off. Nothing was turned on."
