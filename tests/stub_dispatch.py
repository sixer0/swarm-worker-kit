#!/usr/bin/env python3
"""Stand-in for dispatch.py in the pipeline test. Never contacts Swarm.
The brief holds lines the test writes:  SLEEP <seconds>,  RESULT <word>  and optionally  MODE <word>  (printed as the
MODE AFTER line dispatch.py prints when it checked Swarm's mode after the job).
Every start and end is appended to $STUB_LOG as JSON, with the arguments pipeline.py passed."""
import json, os, sys, time
brief = sys.argv[1]
text = open(brief).read()
sleep = float(next((l.split()[1] for l in text.splitlines() if l.startswith("SLEEP ")), "1"))
word = next((l[7:] for l in text.splitlines() if l.startswith("RESULT ")), "ok")
job = os.path.splitext(os.path.basename(brief))[0]
def log(what):
    with open(os.environ["STUB_LOG"], "a") as f:
        f.write(json.dumps({"job": job, "what": what, "t": time.time(), "args": sys.argv[1:]}) + "\n")
log("start")
time.sleep(sleep)
log("end")
mode = next((l[5:] for l in text.splitlines() if l.startswith("MODE ")), None)
print("JOB %s session ses_stub client exit 0" % job)
if mode:
    print("MODE AFTER %s" % mode)
print("EVIDENCE /nonexistent/evidence/%s/20260101T000000Z" % job)
print("RESULT %s (not a verdict on the work)" % word)
sys.exit(0 if word in ("ok", "DONE-CLIENT-STUCK") else 1)
