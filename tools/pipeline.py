#!/usr/bin/env python3
"""Keep up to N Swarm jobs in flight from a queue file, refilling a slot as soon as a job ends.

    python3 -I -W ignore swarm-bridge/pipeline.py QUEUE.json

QUEUE.json (the controller edits it while the pipeline runs; it is re-read every few seconds):
    {
      "name": "wave-1",                 # folder pipeline/<name>/ holds events.log and one log per job
      "width": 8,                        # jobs in flight at most
      "load_max": 30.0,                  # no new start while the 1-minute load average is above this
      "closed": false,                   # true: exit once every listed job has ended
      "after_wave": [["python3", "-I", "swarm-bridge/mission_snapshot.py", "..."],   # optional: argv lists run once
                     ["sh", "swarm-bridge/testdb.sh", "sweep", "job_prefix_"]],      # after DRAINED (AFTER lines)
      "jobs": [
        {"brief": "briefs/<id>.md", "agent": "swarm-coder", "project": "my-project",
         "task": "plain words", "after": ["<id>", ...],            # optional: start only after these ended ok
         "model": "worker",                                         # optional: thinker | worker | worker-fast (kit.config.json)
         "warm_from": "/path/to/project/target", "target_dir": "/tmp/swarm-cargo-x",  # optional
         "gate": "gates/<id>",                     # optional: start only once this file exists (controller's approval)
         "retry": false,                           # optional: no retry of an EMPTY run (default: dispatch's one retry)
         "web": false,                             # optional: true passes --web (read-only web tools, web brief template)
         "keep_cache": false,                      # optional: true keeps the job's caches after it ended
         "on_end": ["python3", "-I", "swarm-bridge/judge_draft.py", "...", "{job}", "{evidence}"]}  # optional
      ]
    }

Gate: a path relative to the kit home under gates/ (for example gates/merged/<row>, which the controller writes after a
clean merge). The job starts only once that file exists. Code chains use gate, never after: after needs the dependency
to end ok (or DONE-CLIENT-STUCK), so a CHECK from noise would block the chain for good, while a gate means "accepted
and merged by the controller", and the next job is cloned from the new tip.

Claims: when pipeline/<name>/claims.txt exists at a job's start (one absolute path per line, for example the
controller's integration worktree), the job's dispatch gets --claims with it, and the path watch marks changes under
those roots CLAIMED (listed, never CHECK). The controller guards those roots with git instead.

Each job runs `dispatch.py BRIEF --agent A --project P [--task T] [--model M] [--web] [--claims FILE]` as its own
process; dispatch uses its one retry only for an EMPTY run (the queue entry "retry": false turns it off with
--no-retry). dispatch.py does every per-job check (brief, template, consent, outside change, path watch).
The pipeline adds only scheduling. Every event is one line in pipeline/<name>/events.log and on stdout:
    START <id>
    END <id> <RESULT word> <evidence folder>
    WAIT load <x> above <max>
    BLOCKED <id> after <id> ended <word>        (a dependency did not end ok: the job is never started)
    PAUSED <id> ...                             (a clean REFUSED: only its dependents wait, the queue goes on)
    STOP <reason>      (no new job starts; running jobs finish)
    GATED <id> waits for <gate>                 (once; the job starts within 3 s of the gate file appearing)
    ONEND <id> started | ok | failed (<code>)   (the job's on_end hook, run in the background after its END)
    CLEAN <id> <what was removed> | kept        (the job's own build caches, after its END and on_end hook)
    DRAINED            (closed, nothing running, no hook running, nothing startable)
    AFTER <command> ok|failed (<code>), see after_wave.log    (one per after_wave command, after DRAINED)
A gated job that never gets its gate keeps a closed queue from draining: remove it from the queue to give up.
A HANG, WRONG PROFILE, REFUSAL IGNORED, PROVIDER DOWN or STOP result (STOP covers dispatch's own stops, such as an
outside change to Swarm's state files) stops new starts: the user or the controller decides before anything else
runs. PROVIDER DOWN also means: tell the owner the model provider cannot be reached.
A REFUSED result (STATUS BLOCKED, no tool call after the refusal) pauses only the jobs that depend on it (after; a
gate is never written for a refused job) when Swarm's mode check after it is clean (dispatch's MODE AFTER ok line).
It stops new starts when the mode check after it is not clean or was not run (a brief refused by dispatch's lint),
or when it is the second REFUSED within 15 minutes (the pattern of a lost consent: every later job would be refused too).
DONE-CLIENT-STUCK counts as ok: the session finished, only its client did not exit (it is left running).
The other result words (CHECK, FORM FAULT, EMPTY, LENGTH STOP, NO REPORT, FALSE REFUSAL) end the job without
stopping the queue; jobs that depend on it by `after` are BLOCKED.
The pipeline never kills, restarts or aborts a job.
A finished job's own caches (target_dir, <temp folder>/swarm-nm-<id>) are deleted after its END and on_end hook
(CLEAN line), except on HANG, PROVIDER DOWN or DONE-CLIENT-STUCK (a client is still running) or with
"keep_cache": true. Only a folder directly under the temp folder and named swarm-cargo-* or swarm-nm-* is ever removed.
A warm target is cloned with `cp -c -R` (an APFS clone on macOS: instant, no space; elsewhere `cp -R --reflink=auto`)
only when target_dir does not exist yet.
"""
import json, os, re, shutil, subprocess, sys, tempfile, time

STOP_WORDS = ("HANG", "WRONG PROFILE", "REFUSAL IGNORED", "PROVIDER DOWN", "STOP")
OK_WORDS = ("ok", "DONE-CLIENT-STUCK")
KEEP_CACHE_WORDS = ("HANG", "PROVIDER DOWN", "DONE-CLIENT-STUCK")  # a swarm run client may still be running
REFUSAL_WINDOW = 15 * 60  # seconds: a second REFUSED inside it stops the queue


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    queue_path = os.path.abspath(sys.argv[1])
    bridge = os.path.dirname(os.path.abspath(__file__))
    home = os.path.dirname(bridge)
    q = load(queue_path)
    if not isinstance(q, dict):
        print("cannot read the queue file as a JSON object: %s" % queue_path)
        return 2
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
    hooks, gated, refusals = {}, set(), []  # on_end processes still running; jobs reported as gated; REFUSED times
    emit("PIPELINE %s width %s from %s" % (name, q.get("width"), queue_path))
    while True:
        q = load(queue_path) or q
        width = max(1, min(int(q.get("width", 4)), 16))
        load_max = float(q.get("load_max", 30.0))
        jobs = {job_id(j): j for j in q.get("jobs", [])}

        for jid, (proc, log) in list(running.items()):
            if proc.poll() is None:
                continue
            log.close()
            word, ev, mode = result_of(os.path.join(out, jid + ".log"))
            ended[jid] = word
            del running[jid]
            emit("END %s %s %s" % (jid, word, ev))
            stop, note = judge_end(jid, word, mode, refusals, time.time())
            if note:
                emit(note)
            if stop and not stopped:
                stopped = stop
                emit("STOP " + stopped)
            start_hook(jobs.get(jid, {}), jid, word, ev, home, out, hooks, emit)
            if jid not in hooks:
                clean(jobs.get(jid, {}), jid, word, emit)

        for jid, (proc, log) in list(hooks.items()):
            if proc.poll() is None:
                continue
            log.close()
            del hooks[jid]
            clean(jobs.get(jid, {}), jid, ended.get(jid, ""), emit)
            emit("ONEND %s %s" % (jid, "ok" if proc.returncode == 0 else
                                  "failed (%s), see %s.on_end.log" % (proc.returncode, jid)))

        startable = schedule(jobs, ended, running, home, gated, emit)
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
            running[jid] = (subprocess.Popen(dispatch_cmd(j, bridge, out), cwd=home, stdout=log, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL), log)
            emit("START %s %s" % (jid, j.get("model", "default")))
            time.sleep(2)  # dispatch.py names evidence folders by the second

        waiting = [jid for jid in gated if jid in jobs and jid not in ended and jid not in running]
        # A job held back only by the load limit is still startable: a closed queue waits for it, never drains past it.
        if not running and not hooks and (stopped or q.get("closed") and not waiting and not startable):
            left = [jid for jid in jobs if jid not in ended]
            emit("DRAINED%s" % (" (not started: %s)" % ", ".join(left) if left else ""))
            after_wave(q, home, out, emit)
            return 1 if stopped else 0
        time.sleep(3)


def dispatch_cmd(j, bridge, out):
    """The dispatch.py argv for one queue entry. No --no-retry by default: dispatch retries only an EMPTY run, once."""
    cmd = [sys.executable, "-I", "-W", "ignore", os.path.join(bridge, "dispatch.py"), j["brief"],
           "--agent", j.get("agent", "build"), "--project", j.get("project", "unsorted")]
    if j.get("retry") is False:
        cmd += ["--no-retry"]
    if j.get("task"):
        cmd += ["--task", j["task"]]
    if j.get("model"):
        cmd += ["--model", j["model"]]
    if j.get("web") is True:
        cmd += ["--web"]
    claims = os.path.join(out, "claims.txt")
    if os.path.isfile(claims):
        cmd += ["--claims", os.path.abspath(claims)]
    return cmd


def judge_end(jid, word, mode, refusals, now):
    """(stop reason or None, extra event line or None) for one END. refusals is the list of REFUSED times; it is
    updated here."""
    if word == "REFUSED":
        refusals[:] = [t for t in refusals if now - t < REFUSAL_WINDOW] + [now]
        if mode != "ok":
            return ("%s ended REFUSED and Swarm's mode check after it is %s" % (jid, mode or "not run"), None)
        if len(refusals) >= 2:
            return ("%s ended REFUSED, the second REFUSED within 15 minutes" % jid, None)
        return (None, "PAUSED %s: REFUSED with STATUS BLOCKED, no call after it and a clean mode check; only the jobs "
                      "that depend on it wait" % jid)
    if word.startswith(STOP_WORDS):
        if word.startswith("PROVIDER DOWN"):
            return ("%s ended PROVIDER DOWN: the model provider cannot be reached; tell the owner" % jid, None)
        return ("%s ended %s" % (jid, word), None)
    return (None, None)


def schedule(jobs, ended, running, home, gated, emit):
    """Mark jobs whose after-dependency ended badly as BLOCKED, report gated jobs once, and return the startable ids."""
    for jid, j in jobs.items():
        if jid in ended or jid in running:
            continue
        bad = [a for a in j.get("after", []) if a in ended and ended[a] not in OK_WORDS]
        if bad:
            ended[jid] = "BLOCKED"
            emit("BLOCKED %s after %s ended %s" % (jid, bad[0], ended[bad[0]]))
    startable = []
    for jid, j in jobs.items():
        if jid in ended or jid in running or not all(ended.get(a) in OK_WORDS for a in j.get("after", [])):
            continue
        gate = gate_path(j, home)
        if gate is False:
            ended[jid] = "BLOCKED"
            emit("BLOCKED %s: gate must be a relative path under gates/" % jid)
        elif gate and not os.path.isfile(gate):
            if jid not in gated:
                gated.add(jid)
                emit("GATED %s waits for %s" % (jid, j["gate"]))
        else:
            startable.append(jid)
    return startable


def gate_path(j, home):
    """None: no gate. False: a gate outside gates/. Else the file whose existence lets the job start. The controller
    writes the file (for example after approving a drafted spec, or gates/merged/<row> after a clean merge), so a
    job can be staged before its input exists."""
    g = j.get("gate")
    if not g:
        return None
    if not isinstance(g, str) or os.path.isabs(g) or ".." in g.split("/") or not g.startswith("gates/"):
        return False
    return os.path.join(home, g)


def start_hook(j, jid, word, ev, home, out, hooks, emit):
    """Start the job's on_end argv in the background ({job}, {word}, {evidence} filled in), so judging a finished job
    never holds up the next start. No shell. Runs whatever the result word: the hook decides what to do with it."""
    argv = j.get("on_end")
    if not argv:
        return
    if not (isinstance(argv, list) and all(isinstance(a, str) for a in argv)):
        emit("ONEND %s skipped: on_end is not an argv list" % jid)
        return
    argv = [a.replace("{job}", jid).replace("{word}", word).replace("{evidence}", ev or "") for a in argv]
    log = open(os.path.join(out, jid + ".on_end.log"), "w")
    try:
        hooks[jid] = (subprocess.Popen(argv, cwd=home, stdout=log, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL), log)
        emit("ONEND %s started" % jid)
    except OSError as e:
        log.close()
        emit("ONEND %s failed to start: %s" % (jid, type(e).__name__))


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


def cache_roots():
    """The temp folders a job cache may live in: /tmp and the process's own temp folder, resolved."""
    return sorted({os.path.realpath(d) for d in ("/tmp", tempfile.gettempdir()) if os.path.isdir(d)})


def clean(j, jid, word, emit):
    """Delete the job's own build caches once it has ended and its on_end hook is done: the Rust target dir
    (target_dir, default <temp>/swarm-cargo-<id>) and the node_modules dir (<temp>/swarm-nm-<id>). Both are rebuilt
    from source and hold no result: the evidence folder and the job folder keep everything the controller judges.
    Skipped on HANG, PROVIDER DOWN and DONE-CLIENT-STUCK (a swarm run client is still running) and when the queue
    entry says "keep_cache": true. A path is removed only when it is a folder directly under a temp folder (/tmp or
    the process's own) whose name starts with swarm-cargo- or swarm-nm-."""
    if word.startswith(KEEP_CACHE_WORDS) or j.get("keep_cache"):
        emit("CLEAN %s kept" % jid)
        return
    roots = cache_roots()
    paths = {j["target_dir"]} if j.get("target_dir") else set()
    for r in roots:
        paths.update([os.path.join(r, "swarm-nm-" + jid)] + ([] if paths else [os.path.join(r, "swarm-cargo-" + jid)]))
    freed = []
    for p in sorted(paths):
        real = os.path.realpath(p)
        parent, base = os.path.split(real)
        if parent not in roots or not base.startswith(("swarm-cargo-", "swarm-nm-")) or base in ("swarm-cargo-", "swarm-nm-"):
            continue
        if os.path.isdir(real):
            shutil.rmtree(real, ignore_errors=True)
            freed.append(base)
    emit("CLEAN %s %s" % (jid, ", ".join(freed) if freed else "nothing to remove"))


def warm(j, emit):
    src, dst = j.get("warm_from"), j.get("target_dir")
    if not (src and dst) or os.path.exists(dst) or not os.path.isdir(src):
        return
    flags = ["-c", "-R"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]
    rc = subprocess.call(["cp"] + flags + [src, dst], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    emit("WARM %s %s" % (dst, "cloned" if rc == 0 else "clone failed, cold build"))


def result_of(log_path):
    """(RESULT word, evidence folder, MODE AFTER value) from one job's dispatch log; the last attempt wins."""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return "NO LOG", "-", ""
    word = re.findall(r"^RESULT (.+?)(?: \(not a verdict on the work\))?$", text, re.M)
    ev = re.findall(r"^EVIDENCE (\S+)", text, re.M)
    mode = re.findall(r"^MODE AFTER (\S+)", text, re.M)
    if word:
        return word[-1], ev[-1] if ev else "-", mode[-1] if mode else ""
    for line in text.splitlines():
        if line.startswith(("STOP:", "HANG session", "REFUSED:")):
            return line.split(":")[0].split(" session")[0], "-", ""
    return "NO RESULT", "-", ""


if __name__ == "__main__":
    sys.exit(main())
