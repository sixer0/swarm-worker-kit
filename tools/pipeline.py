#!/usr/bin/env python3
"""Keep up to N Swarm jobs in flight from a queue file, refilling a slot as soon as a job ends.

    python3 -I -W ignore swarm-bridge/pipeline.py QUEUE.json

QUEUE.json (the controller edits it while the pipeline runs; it is re-read every few seconds):
    {
      "name": "wave-1",                 # folder pipeline/<name>/ holds events.log and one log per job
      "width": 8,                        # jobs in flight at most
      "load_max": 14.0,                  # no new start while the 1-minute load average is above this
      "closed": false,                   # true: exit once every listed job has ended
      "after_wave": [["python3", "-I", "swarm-bridge/mission_snapshot.py", "..."],   # optional: argv lists run once
                     ["sh", "swarm-bridge/testdb.sh", "sweep", "job_prefix_"]],      # after DRAINED (AFTER lines)
      "jobs": [
        {"brief": "briefs/<id>.md", "agent": "swarm-coder", "project": "my-project",
         "task": "plain words", "after": ["<id>", ...],            # optional: start only after these ended ok
         "model": "worker",                                         # optional: thinker | worker | worker-fast (kit.config.json)
         "warm_from": "/path/to/project/target", "target_dir": "/tmp/swarm-cargo-x"}  # optional
      ]
    }

Each job runs `dispatch.py BRIEF --agent A --project P --task T [--model M] --no-retry` as its own process.
dispatch.py does every per-job check (brief, template, consent, outside change, path watch).
The pipeline adds only scheduling. Every event is one line in pipeline/<name>/events.log and on stdout:
    START <id>
    END <id> <RESULT word> <evidence folder>
    WAIT load <x> above <max>
    BLOCKED <id> after <id> ended <word>        (a dependency did not end ok: the job is never started)
    STOP <reason>      (no new job starts; running jobs finish)
    DRAINED            (closed, nothing running, nothing startable)
    AFTER <command> ok|failed (<code>), see after_wave.log    (one per after_wave command, after DRAINED)
A HANG, WRONG PROFILE, REFUSED, REFUSAL IGNORED or STOP result stops new starts: the user or the
controller decides before anything else runs. The pipeline never kills, restarts or aborts a job.
A warm target is cloned with `cp -c -R` (an APFS clone on macOS: instant, no space; elsewhere `cp -R --reflink=auto`)
only when target_dir does not exist yet.
"""
import json, os, re, subprocess, sys, time

STOP_WORDS = ("HANG", "WRONG PROFILE", "REFUSAL IGNORED", "REFUSED", "STOP")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    queue_path = os.path.abspath(sys.argv[1])
    bridge = os.path.dirname(os.path.abspath(__file__))
    home = os.path.dirname(bridge)
    q = load(queue_path)
    name = q.get("name") or os.path.splitext(os.path.basename(queue_path))[0]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", name):
        print("bad pipeline name: %r" % name)
        return 2
    out = os.path.join(home, "pipeline", name)
    os.makedirs(out, exist_ok=True)
    events = open(os.path.join(out, "events.log"), "a", buffering=1)

    def emit(line):
        stamp = time.strftime("%H:%M:%S")
        events.write("%s %s\n" % (stamp, line))
        print("%s %s" % (stamp, line), flush=True)

    running, ended, stopped, last_wait = {}, {}, None, 0.0
    emit("PIPELINE %s width %s from %s" % (name, q.get("width"), queue_path))
    while True:
        q = load(queue_path) or q
        width = max(1, min(int(q.get("width", 4)), 16))
        load_max = float(q.get("load_max", 14.0))
        jobs = {job_id(j): j for j in q.get("jobs", [])}

        for jid, (proc, log) in list(running.items()):
            if proc.poll() is None:
                continue
            log.close()
            word, ev = result_of(os.path.join(out, jid + ".log"))
            ended[jid] = word
            del running[jid]
            emit("END %s %s %s" % (jid, word, ev))
            if word.startswith(STOP_WORDS) and not stopped:
                stopped = "%s ended %s" % (jid, word)
                emit("STOP " + stopped)

        for jid, j in jobs.items():
            if jid in ended or jid in running:
                continue
            bad = [a for a in j.get("after", []) if a in ended and ended[a] != "ok"]
            if bad:
                ended[jid] = "BLOCKED"
                emit("BLOCKED %s after %s ended %s" % (jid, bad[0], ended[bad[0]]))

        startable = [jid for jid, j in jobs.items() if jid not in ended and jid not in running
                     and all(ended.get(a) == "ok" for a in j.get("after", []))]
        while startable and not stopped and len(running) < width:
            la = os.getloadavg()[0]
            if la > load_max:
                if time.time() - last_wait > 60:
                    emit("WAIT load %.1f above %.1f" % (la, load_max))
                    last_wait = time.time()
                break
            jid = startable.pop(0)
            j = jobs[jid]
            warm(j, emit)
            log = open(os.path.join(out, jid + ".log"), "w")
            cmd = [sys.executable, "-I", "-W", "ignore", os.path.join(bridge, "dispatch.py"), j["brief"],
                   "--agent", j.get("agent", "build"), "--project", j.get("project", "unsorted"), "--no-retry"]
            if j.get("task"):
                cmd += ["--task", j["task"]]
            if j.get("model"):
                cmd += ["--model", j["model"]]
            running[jid] = (subprocess.Popen(cmd, cwd=home, stdout=log, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL), log)
            emit("START %s %s" % (jid, j.get("model", "default")))
            time.sleep(2)  # dispatch.py names evidence folders by the second

        if not running and (q.get("closed") or stopped):
            left = [jid for jid in jobs if jid not in ended]
            emit("DRAINED%s" % (" (not started: %s)" % ", ".join(left) if left else ""))
            after_wave(q, home, out, emit)
            return 1 if stopped else 0
        time.sleep(3)


def after_wave(q, home, out, emit):
    """Run the queue's after_wave commands once, in order, after DRAINED (also after a STOP drain): typically the
    progress-board refresh and `testdb.sh sweep <prefix>`. Each is an argv list written by the controller; no shell,
    cwd is the kit home, 600 s each. A failure is reported and the next command still runs. Nothing here can start,
    stop or change a Swarm job."""
    cmds = q.get("after_wave") or []
    if not isinstance(cmds, list):
        emit("AFTER skipped: after_wave is not a list")
        return
    with open(os.path.join(out, "after_wave.log"), "a") as log:
        for argv in cmds:
            if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
                emit("AFTER skipped: not an argv list: %s" % json.dumps(argv)[:120])
                continue
            first = next((a for a in argv[1:] if not a.startswith("-")), "")
            name = " ".join(filter(None, [os.path.basename(argv[0]), os.path.basename(first)[:40]]))
            try:
                code = subprocess.call(argv, cwd=home, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                       timeout=600)
            except (OSError, subprocess.TimeoutExpired) as e:
                code = "error %s" % type(e).__name__
            emit("AFTER %s %s" % (name, "ok" if code == 0 else "failed (%s), see after_wave.log" % code))


def job_id(j):
    return os.path.splitext(os.path.basename(j["brief"]))[0]


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None  # a half-written queue file: keep the last good one


def warm(j, emit):
    src, dst = j.get("warm_from"), j.get("target_dir")
    if not (src and dst) or os.path.exists(dst) or not os.path.isdir(src):
        return
    flags = ["-c", "-R"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]
    rc = subprocess.call(["cp"] + flags + [src, dst], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    emit("WARM %s %s" % (dst, "cloned" if rc == 0 else "clone failed, cold build"))


def result_of(log_path):
    try:
        text = open(log_path, encoding="utf-8", errors="replace").read()
    except OSError:
        return "NO LOG", "-"
    word = re.findall(r"^RESULT (.+?)(?: \(not a verdict on the work\))?$", text, re.M)
    ev = re.findall(r"^EVIDENCE (\S+)", text, re.M)
    if word:
        return word[-1], ev[-1] if ev else "-"
    for line in text.splitlines():
        if line.startswith(("STOP:", "HANG session", "REFUSED:")):
            return line.split(":")[0].split(" session")[0], "-"
    return "NO RESULT", "-"


if __name__ == "__main__":
    sys.exit(main())
