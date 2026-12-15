#!/usr/bin/env python3
"""Offline test of tools/pipeline.py against a stub dispatcher: width, refill, after, the stop rule (HANG, WRONG PROFILE,
REFUSAL IGNORED, PROVIDER DOWN, STOP; a clean REFUSED only pauses its dependents; two REFUSED within 15 minutes stop),
result words, queue edits mid-run, load_max, flags passed to dispatch.py (--model, --no-retry, --web, --claims),
after_wave commands, gates, on_end hooks and cache cleaning. Needs no Swarm. Run: python3 -I tests/test_pipeline.py"""
import importlib.util, json, os, shutil, subprocess, sys, tempfile, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> %s" % detail))
    if not cond:
        FAILS.append(name)


def setup():
    home = tempfile.mkdtemp(prefix="kit-pipe-")
    bridge = os.path.join(home, "swarm-bridge")
    os.makedirs(bridge)
    os.makedirs(os.path.join(home, "briefs"))
    os.makedirs(os.path.join(home, "queues"))
    shutil.copy(os.path.join(REPO, "tools", "pipeline.py"), bridge)
    shutil.copy(os.path.join(REPO, "tests", "stub_dispatch.py"), os.path.join(bridge, "dispatch.py"))
    return home


def brief(home, job, sleep=1.0, word="ok", mode=None):
    with open(os.path.join(home, "briefs", job + ".md"), "w") as f:
        f.write("JOB: %s\nSLEEP %s\nRESULT %s\n" % (job, sleep, word) + ("MODE %s\n" % mode if mode else ""))
    return "briefs/%s.md" % job


def write_queue(home, name, q):
    p = os.path.join(home, "queues", name + ".json")
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(q, f)
    os.replace(tmp, p)  # the pipeline must never see a half-written file
    return p


def run(home, qpath, timeout=120, during=None):
    log = os.path.join(home, "stub.log")
    env = dict(os.environ, STUB_LOG=log)
    p = subprocess.Popen([sys.executable, "-I", "-W", "ignore", os.path.join(home, "swarm-bridge", "pipeline.py"), qpath],
                         cwd=home, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if during:
        during()
    out, _ = p.communicate(timeout=timeout)
    rows = [json.loads(l) for l in open(log)] if os.path.exists(log) else []
    return p.returncode, out, rows


def max_parallel(rows):
    now, top = 0, 0
    for r in sorted(rows, key=lambda r: (r["t"], r["what"] == "start")):
        now += 1 if r["what"] == "start" else -1
        top = max(top, now)
    return top


def stop_lines(out):
    """The STOP events (a line whose event word is STOP), not result words that merely contain it, like LENGTH STOP."""
    return [l for l in out.splitlines() if l.split(" ", 2)[1:2] == ["STOP"]]


def started(rows):
    return [r["job"] for r in rows if r["what"] == "start"]


def t_width_refill():
    home = setup()
    jobs = [{"brief": brief(home, "w%d" % i, sleep=3), "agent": "build", "project": "t", "task": "job %d" % i,
             **({"model": "worker"} if i == 0 else {})} for i in range(5)]
    q = write_queue(home, "width", {"name": "width", "width": 2, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q)
    check("width: exit 0", rc == 0, out)
    check("width: all 5 jobs ran", sorted(started(rows)) == ["w%d" % i for i in range(5)], started(rows))
    check("width: never more than 2 at once", max_parallel(rows) == 2, max_parallel(rows))
    check("width: 5 END ok lines", out.count(" ok /nonexistent") == 5, out)
    check("width: DRAINED", "DRAINED" in out and "not started" not in out, out)
    first_end = min(r["t"] for r in rows if r["what"] == "end")
    third = sorted(r["t"] for r in rows if r["what"] == "start")[2]
    check("refill: third job starts within 5 s of the first end", 0 <= third - first_end < 5, third - first_end)
    w0 = next(r for r in rows if r["job"] == "w0")
    check("model passthrough: --model worker", w0["args"][-2:] == ["--model", "worker"], w0["args"])
    check("task passthrough: --task", "--task" in w0["args"] and "job 0" in w0["args"], w0["args"])
    check("events.log written", os.path.exists(os.path.join(home, "pipeline", "width", "events.log")))
    shutil.rmtree(home)


def t_after():
    home = setup()
    jobs = [{"brief": brief(home, "a", sleep=1)},
            {"brief": brief(home, "b", sleep=1, word="CHECK")},
            {"brief": brief(home, "c", sleep=1), "after": ["a"]},
            {"brief": brief(home, "d", sleep=1), "after": ["b"]}]
    q = write_queue(home, "after", {"name": "after", "width": 4, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q)
    s = started(rows)
    a_end = next(r["t"] for r in rows if r["job"] == "a" and r["what"] == "end")
    c_start = next((r["t"] for r in rows if r["job"] == "c" and r["what"] == "start"), None)
    check("after: c starts only after a ended ok", c_start is not None and c_start >= a_end, (c_start, a_end))
    check("after: d never starts (b ended CHECK)", "d" not in s, s)
    check("after: BLOCKED line for d", "BLOCKED d after b ended CHECK" in out, out)
    check("after: CHECK does not stop the pipeline", "STOP" not in out, out)
    shutil.rmtree(home)


def t_stop():
    home = setup()
    jobs = [{"brief": brief(home, "r1", sleep=1, word="HANG")},
            {"brief": brief(home, "long", sleep=4)},
            {"brief": brief(home, "later1", sleep=1)},
            {"brief": brief(home, "later2", sleep=1)}]
    q = write_queue(home, "stop", {"name": "stop", "width": 2, "load_max": 1000, "closed": False, "jobs": jobs})
    rc, out, rows = run(home, q)
    s = started(rows)
    check("STOP: line written after HANG", "STOP r1 ended HANG" in out, out)
    check("STOP: running job finished", any(r["job"] == "long" and r["what"] == "end" for r in rows), rows)
    check("STOP: no new start after it", "later1" not in s and "later2" not in s, s)
    check("STOP: DRAINED names the jobs not started", "not started: later1, later2" in out, out)
    check("STOP: exit 1", rc == 1, rc)
    shutil.rmtree(home)


def t_stop_words():
    """Every word of the stop rule stops the queue, even with a clean mode check; PROVIDER DOWN tells the owner."""
    for word in ("WRONG PROFILE", "REFUSAL IGNORED", "PROVIDER DOWN", "STOP"):
        home = setup()
        jobs = [{"brief": brief(home, "bad", sleep=1, word=word)}, {"brief": brief(home, "next", sleep=1)}]
        q = write_queue(home, "sw", {"name": "sw", "width": 1, "load_max": 1000, "closed": True, "jobs": jobs})
        rc, out, rows = run(home, q)
        check("stop word %s: STOP line" % word, "STOP bad ended %s" % word in out, out)
        check("stop word %s: the next job never starts, exit 1" % word, started(rows) == ["bad"] and rc == 1,
              (started(rows), rc))
        if word == "PROVIDER DOWN":
            check("stop word PROVIDER DOWN: the STOP line says to tell the owner",
                  "the model provider cannot be reached; tell the owner" in out, out)
        shutil.rmtree(home)


def t_result_words_no_stop():
    """The other words end the job and block its dependents, but never stop the queue."""
    words = ("CHECK", "FORM FAULT", "EMPTY", "LENGTH STOP", "NO REPORT", "FALSE REFUSAL")
    home = setup()
    jobs = []
    for i, w in enumerate(words):
        jobs.append({"brief": brief(home, "j%d" % i, sleep=1, word=w)})
        jobs.append({"brief": brief(home, "d%d" % i, sleep=1), "after": ["j%d" % i]})
    jobs.append({"brief": brief(home, "last", sleep=1)})
    q = write_queue(home, "words", {"name": "words", "width": 8, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q)
    s = started(rows)
    check("result words: no STOP for CHECK, FORM FAULT, EMPTY, LENGTH STOP, NO REPORT, FALSE REFUSAL",
          not stop_lines(out), out)
    for i, w in enumerate(words):
        check("result words: %s blocks its dependent" % w, "BLOCKED d%d after j%d ended %s" % (i, i, w) in out, out)
    check("result words: dependents never start, independent job runs", not any(x.startswith("d") for x in s)
          and "last" in s, s)
    check("result words: exit 0", rc == 0, rc)
    shutil.rmtree(home)


def t_done_client_stuck():
    home = setup()
    jobs = [{"brief": brief(home, "stuck", sleep=1, word="DONE-CLIENT-STUCK")},
            {"brief": brief(home, "nxt", sleep=1), "after": ["stuck"]}]
    q = write_queue(home, "dcs", {"name": "dcs", "width": 2, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q)
    check("DONE-CLIENT-STUCK counts as ok for after", "nxt" in started(rows) and "BLOCKED" not in out, out)
    check("DONE-CLIENT-STUCK does not stop the queue", not stop_lines(out) and rc == 0, (rc, out))
    shutil.rmtree(home)


def t_refused():
    # a clean REFUSED (mode ok): only its dependents wait, the queue goes on
    home = setup()
    jobs = [{"brief": brief(home, "ra", sleep=1, word="REFUSED", mode="ok")},
            {"brief": brief(home, "rb", sleep=1), "after": ["ra"]},
            {"brief": brief(home, "rc", sleep=1)},
            {"brief": brief(home, "rd", sleep=1), "after": ["rc"]}]
    q = write_queue(home, "ref", {"name": "ref", "width": 1, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q)
    check("REFUSED clean: PAUSED line", "PAUSED ra: REFUSED with STATUS BLOCKED" in out, out)
    check("REFUSED clean: no STOP", not stop_lines(out), out)
    check("REFUSED clean: dependent BLOCKED", "BLOCKED rb after ra ended REFUSED" in out, out)
    check("REFUSED clean: independent jobs still run", started(rows) == ["ra", "rc", "rd"], started(rows))
    check("REFUSED clean: exit 0", rc == 0, rc)
    shutil.rmtree(home)

    # a second REFUSED within 15 minutes stops the queue
    home = setup()
    jobs = [{"brief": brief(home, "r1", sleep=1, word="REFUSED", mode="ok")},
            {"brief": brief(home, "r2", sleep=1, word="REFUSED", mode="ok")},
            {"brief": brief(home, "r3", sleep=1)}]
    q = write_queue(home, "ref2", {"name": "ref2", "width": 1, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q)
    check("REFUSED twice: first only pauses", "PAUSED r1" in out, out)
    check("REFUSED twice: STOP names the second REFUSED", "STOP r2 ended REFUSED, the second REFUSED within 15 minutes" in out, out)
    check("REFUSED twice: r3 never starts, exit 1", started(rows) == ["r1", "r2"] and rc == 1, (started(rows), rc))
    shutil.rmtree(home)

    # a REFUSED whose mode check is not clean, or was not run, stops at once
    for mode, said in (("dirty", "is dirty"), (None, "is not run")):
        home = setup()
        jobs = [{"brief": brief(home, "r1", sleep=1, word="REFUSED", mode=mode)}, {"brief": brief(home, "r3", sleep=1)}]
        q = write_queue(home, "ref3", {"name": "ref3", "width": 1, "load_max": 1000, "closed": True, "jobs": jobs})
        rc, out, rows = run(home, q)
        check("REFUSED mode %s: STOP at once" % mode, "STOP r1 ended REFUSED and Swarm's mode check after it %s" % said in out,
              out)
        check("REFUSED mode %s: no PAUSED, next job never starts" % mode, "PAUSED" not in out and started(rows) == ["r1"],
              (started(rows), out))
        shutil.rmtree(home)


def t_flags():
    home = setup()
    os.makedirs(os.path.join(home, "pipeline", "flags"))
    claims_path = os.path.join(home, "pipeline", "flags", "claims.txt")

    def write_claims():
        time.sleep(1)  # while the first job (no claims file yet) runs
        with open(claims_path, "w") as f:
            f.write("/some/integration/worktree\n")
    jobs = [{"brief": brief(home, "plain", sleep=3), "agent": "swarm-coder", "project": "p"},
            {"brief": brief(home, "noretry", sleep=1), "retry": False, "web": True, "model": "thinker", "task": "t t"}]
    q = write_queue(home, "flags", {"name": "flags", "width": 1, "load_max": 1000, "closed": True, "jobs": jobs})
    rc, out, rows = run(home, q, during=write_claims)
    a = {r["job"]: r["args"] for r in rows if r["what"] == "start"}
    check("flags: default has no --no-retry (dispatch's one retry for EMPTY)", "--no-retry" not in a["plain"], a["plain"])
    check("flags: --agent and --project passed", a["plain"][1:5] == ["--agent", "swarm-coder", "--project", "p"], a["plain"])
    check("flags: no --claims while claims.txt does not exist yet", "--claims" not in a["plain"], a["plain"])
    check("flags: --claims <abs path> once claims.txt exists", a["noretry"][a["noretry"].index("--claims") + 1] == claims_path
          if "--claims" in a["noretry"] else False, a["noretry"])
    check("flags: retry false gives --no-retry, web true gives --web", "--no-retry" in a["noretry"] and "--web" in a["noretry"],
          a["noretry"])
    check("flags: --task and --model passed", a["noretry"][a["noretry"].index("--model") + 1] == "thinker"
          and a["noretry"][a["noretry"].index("--task") + 1] == "t t", a["noretry"])
    shutil.rmtree(home)


def t_load_max():
    home = setup()
    q = write_queue(home, "load", {"name": "load", "width": 2, "load_max": 0.0, "closed": True,
                                   "jobs": [{"brief": brief(home, "held", sleep=1)}]})

    def relax():
        time.sleep(7)  # a closed queue must not drain while a job is only held back by the load limit
        write_queue(home, "load", {"name": "load", "width": 2, "load_max": 1000, "closed": True,
                                   "jobs": [{"brief": "briefs/held.md"}]})
    rc, out, rows = run(home, q, during=relax)
    check("load_max: WAIT load line while the limit is exceeded", "WAIT load" in out and "above 0.0" in out, out)
    check("load_max: the closed queue did not drain past the held job", started(rows) == ["held"]
          and out.index("WAIT load") < out.index("START held") < out.index("DRAINED"), out)
    check("load_max: exit 0", rc == 0, rc)
    shutil.rmtree(home)

    # the default limit is 30 (a queue without load_max)
    src = open(os.path.join(REPO, "tools", "pipeline.py")).read()
    check("load_max: default 30.0", 'q.get("load_max", 30.0)' in src)


def t_clean():
    tmp = tempfile.gettempdir()
    uniq = "kt%d" % os.getpid()
    home = setup()
    py = sys.executable

    def mk(path):
        os.makedirs(path)
        open(os.path.join(path, "artifact"), "w").write("x")
        return path
    paths = {}
    for jid in ("c-ok", "c-hang", "c-keep", "c-out", "c-hook", "c-bare"):
        paths[jid] = mk(os.path.join(tmp, "swarm-cargo-%s-%s" % (uniq, jid)))
    nm_ok = mk(os.path.join(tmp, "swarm-nm-c-ok"))  # the node cache name is derived from the job id
    outside = mk(os.path.join(home, "somewhere-else"))
    hook = [py, "-c", "import os, sys, time; time.sleep(3); open('hook-saw-cache.txt', 'w').write(str(os.path.isdir(sys.argv[1])))",
            paths["c-hook"]]
    jobs = [{"brief": brief(home, "c-ok", sleep=1), "target_dir": paths["c-ok"]},
            {"brief": brief(home, "c-hang", sleep=1, word="HANG"), "target_dir": paths["c-hang"]},
            {"brief": brief(home, "c-keep", sleep=1), "target_dir": paths["c-keep"], "keep_cache": True},
            {"brief": brief(home, "c-out", sleep=1), "target_dir": outside},
            {"brief": brief(home, "c-hook", sleep=1), "target_dir": paths["c-hook"], "on_end": hook},
            {"brief": brief(home, "c-bare", sleep=1), "target_dir": tmp}]
    try:
        q = write_queue(home, "clean", {"name": "clean", "width": 6, "load_max": 1000, "closed": True, "jobs": jobs})
        rc, out, rows = run(home, q)
        check("clean: the cache of an ended job is deleted, CLEAN line names it",
              not os.path.exists(paths["c-ok"]) and any(
                  l.split(" ", 1)[1].startswith("CLEAN c-ok ") and "swarm-cargo-%s-c-ok" % uniq in l
                  for l in out.splitlines() if " " in l), out)
        check("clean: the node cache of the job id is deleted too", not os.path.exists(nm_ok), nm_ok)
        check("clean: HANG keeps the cache (a client may still run)", os.path.isdir(paths["c-hang"]) and "CLEAN c-hang kept" in out, out)
        check("clean: keep_cache true keeps it", os.path.isdir(paths["c-keep"]) and "CLEAN c-keep kept" in out, out)
        check("clean: a target_dir outside the temp folder is never removed", os.path.isdir(outside)
              and "CLEAN c-out nothing to remove" in out, out)
        check("clean: the temp folder itself is never removed", os.path.isdir(tmp) and "CLEAN c-bare nothing to remove" in out, out)
        saw = os.path.join(home, "hook-saw-cache.txt")
        check("clean: after the on_end hook, not before", os.path.exists(saw) and open(saw).read() == "True"
              and not os.path.exists(paths["c-hook"]) and out.index("CLEAN c-hook") > out.index("END c-hook"), out)
        check("clean: STOP drain still exits 1 only for the HANG", rc == 1, rc)
    finally:
        for p in list(paths.values()) + [nm_ok]:
            shutil.rmtree(p, ignore_errors=True)
        shutil.rmtree(home)


def t_units():
    """The pure parts of pipeline.py, in process."""
    spec = importlib.util.spec_from_file_location("pipeline_under_test", os.path.join(REPO, "tools", "pipeline.py"))
    pl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pl)
    now = 10000.0
    check("unit judge_end: ok never stops", pl.judge_end("a", "ok", "", [], now) == (None, None))
    check("unit judge_end: DONE-CLIENT-STUCK never stops", pl.judge_end("a", "DONE-CLIENT-STUCK", "", [], now) == (None, None))
    for w in ("CHECK", "EMPTY", "FORM FAULT", "LENGTH STOP", "NO REPORT", "FALSE REFUSAL", "NO LOG", "NO RESULT"):
        check("unit judge_end: %s never stops" % w, pl.judge_end("a", w, "ok", [], now) == (None, None), w)
    for w in ("HANG", "WRONG PROFILE", "REFUSAL IGNORED", "PROVIDER DOWN", "STOP"):
        stop, _ = pl.judge_end("a", w, "ok", [], now)
        check("unit judge_end: %s stops" % w, bool(stop) and stop.startswith("a ended " + w), stop)
    old = [now - pl.REFUSAL_WINDOW - 1]
    stop, note = pl.judge_end("a", "REFUSED", "ok", old, now)
    check("unit judge_end: a REFUSED older than 15 minutes does not count", stop is None and note and old[-1] == now, (stop, old))
    recent = [now - 60]
    stop, _ = pl.judge_end("a", "REFUSED", "ok", recent, now)
    check("unit judge_end: a REFUSED 1 minute after another stops", stop and "second REFUSED within 15 minutes" in stop, stop)
    ended = {"x": "DONE-CLIENT-STUCK", "y": "REFUSED", "z": "ok"}
    jobs = {"a": {"brief": "briefs/a.md", "after": ["x", "z"]}, "b": {"brief": "briefs/b.md", "after": ["y"]},
            "c": {"brief": "briefs/c.md", "after": ["nobody-yet"]}}
    lines = []
    startable = pl.schedule(jobs, ended, {}, "/nonexistent", set(), lines.append)
    check("unit schedule: after ok/DONE-CLIENT-STUCK starts, after REFUSED blocks, unknown dependency waits",
          startable == ["a"] and ended.get("b") == "BLOCKED" and "c" not in ended and len(lines) == 1, (startable, ended, lines))
    tmp = tempfile.mkdtemp(prefix="kit-pipe-unit-")
    log = os.path.join(tmp, "j.log")
    open(log, "w").write("x\nMODE AFTER ok\nEVIDENCE /e/1\nRESULT EMPTY (not a verdict on the work)\n"
                         "MODE AFTER dirty\nEVIDENCE /e/2\nRESULT PROVIDER DOWN (not a verdict on the work)\n")
    check("unit result_of: last attempt wins, word, evidence and MODE AFTER", pl.result_of(log) == ("PROVIDER DOWN", "/e/2", "dirty"),
          pl.result_of(log))
    open(log, "w").write("REFUSED: lint says no\n")
    check("unit result_of: a bare REFUSED: line", pl.result_of(log) == ("REFUSED", "-", ""), pl.result_of(log))
    open(log, "w").write("HANG session ses_1 silent for 15 minutes\n")
    check("unit result_of: a bare HANG line", pl.result_of(log) == ("HANG", "-", ""), pl.result_of(log))
    check("unit result_of: no log", pl.result_of(os.path.join(tmp, "none.log")) == ("NO LOG", "-", ""))
    shutil.rmtree(tmp)


def t_queue_edit():
    home = setup()
    q = write_queue(home, "edit", {"name": "edit", "width": 3, "load_max": 1000, "closed": False,
                                   "jobs": [{"brief": brief(home, "first", sleep=10)}]})

    def edit():
        time.sleep(2)  # the pipeline has started "first" and re-reads the queue every 3 s
        brief(home, "added1", sleep=1)
        brief(home, "added2", sleep=1)
        write_queue(home, "edit", {"name": "edit", "width": 3, "load_max": 1000, "closed": True,
                                   "jobs": [{"brief": "briefs/first.md"}, {"brief": "briefs/added1.md"},
                                            {"brief": "briefs/added2.md"}]})
    rc, out, rows = run(home, q, during=edit)
    s = started(rows)
    check("queue edit: jobs added mid-run are started", "added1" in s and "added2" in s, s)
    check("queue edit: added jobs start while the first still runs", any(
        r["job"] == "added1" and r["what"] == "start" and r["t"] < next(x["t"] for x in rows if x["job"] == "first" and x["what"] == "end")
        for r in rows), rows)
    check("queue edit: closed:true ends it (DRAINED, exit 0)", rc == 0 and "DRAINED" in out, out)
    shutil.rmtree(home)


def t_after_wave():
    home = setup()
    py = sys.executable
    q = write_queue(home, "aw", {"name": "aw", "width": 2, "load_max": 1000, "closed": True,
                                 "jobs": [{"brief": brief(home, "one", sleep=1)}],
                                 "after_wave": [[py, "-c", "open('marker.txt', 'w').write('ran')"],
                                                "not a list",
                                                [py, "-c", "import sys; print('second'); sys.exit(3)"],
                                                [py, "-c", "print('third ran')"]]})
    rc, out, rows = run(home, q)
    lines = out.splitlines()
    first_after = next((i for i, l in enumerate(lines) if "AFTER" in l), -1)
    drained = next((i for i, l in enumerate(lines) if "DRAINED" in l), -1)
    check("after_wave: runs only after DRAINED", 0 <= drained < first_after, out)
    check("after_wave: runs in the kit home", os.path.exists(os.path.join(home, "marker.txt")), os.listdir(home))
    check("after_wave: an ok command gives AFTER ... ok", sum(1 for l in lines if l.endswith(" ok") and "AFTER" in l) == 2, out)
    check("after_wave: a non-list entry is skipped", "AFTER skipped: not an argv list" in out, out)
    check("after_wave: a failure is reported with its code", "failed (3), see after_wave.log" in out, out)
    log = open(os.path.join(home, "pipeline", "aw", "after_wave.log")).read()
    check("after_wave: a failure does not stop the next command", "third ran" in log and "second" in log, log)
    ev = open(os.path.join(home, "pipeline", "aw", "events.log")).read()
    check("after_wave: AFTER lines are in events.log", ev.count("AFTER") == 4, ev)
    check("after_wave: the pipeline still exits 0", rc == 0, rc)
    shutil.rmtree(home)

    home = setup()
    q = write_queue(home, "aws", {"name": "aws", "width": 1, "load_max": 1000, "closed": False,
                                  "jobs": [{"brief": brief(home, "r1", sleep=1, word="HANG")},
                                           {"brief": brief(home, "never", sleep=1)}],
                                  "after_wave": [[py, "-c", "print('swept')"]]})
    rc, out, rows = run(home, q)
    check("after_wave: also runs after a STOP drain", "STOP" in out and "AFTER" in out and out.index("DRAINED") < out.index("AFTER"), out)
    shutil.rmtree(home)

    home = setup()
    q = write_queue(home, "awn", {"name": "awn", "width": 1, "load_max": 1000, "closed": True,
                                  "jobs": [{"brief": brief(home, "one", sleep=1)}], "after_wave": "sh sweep.sh"})
    rc, out, rows = run(home, q)
    check("after_wave: a string is never run through a shell", "AFTER skipped: after_wave is not a list" in out, out)
    shutil.rmtree(home)


def t_gate():
    home = setup()
    gate_t = {}

    def open_gate():
        time.sleep(6)  # the gated job must still be waiting here
        os.makedirs(os.path.join(home, "gates"), exist_ok=True)
        open(os.path.join(home, "gates", "coder"), "w").close()
        gate_t["t"] = time.time()
    q = write_queue(home, "gate", {"name": "gate", "width": 4, "load_max": 1000, "closed": True,
                                   "jobs": [{"brief": brief(home, "drafter", sleep=1)},
                                            {"brief": brief(home, "coder", sleep=1), "gate": "gates/coder"},
                                            {"brief": brief(home, "outside", sleep=1), "gate": "../gates/x"},
                                            {"brief": brief(home, "abs", sleep=1), "gate": "/tmp/x"}]})
    rc, out, rows = run(home, q, during=open_gate)
    s = started(rows)
    check("gate: GATED line written once", out.count("GATED coder waits for gates/coder") == 1, out)
    coder_start = next((r["t"] for r in rows if r["job"] == "coder" and r["what"] == "start"), None)
    check("gate: the job starts only after the gate file appears", coder_start is not None and "t" in gate_t
          and coder_start >= gate_t["t"], (coder_start, gate_t))
    check("gate: it starts within a few seconds of the gate", coder_start is not None and coder_start - gate_t.get("t", 0) < 8,
          (coder_start, gate_t))
    check("gate: the closed queue did not drain while the gate was shut",
          out.index("DRAINED") > out.index("START coder") if "START coder" in out else False, out)
    check("gate: a gate outside gates/ is BLOCKED", "BLOCKED outside: gate must be a relative path under gates/" in out, out)
    check("gate: an absolute gate is BLOCKED", "BLOCKED abs: gate must be a relative path under gates/" in out, out)
    check("gate: blocked gated jobs never start", "outside" not in s and "abs" not in s, s)
    check("gate: exit 0 after DRAINED", rc == 0, rc)
    shutil.rmtree(home)


def t_on_end():
    home = setup()
    py = sys.executable
    hook_ok = [py, "-c", "import sys, time; time.sleep(3); open('hook-' + sys.argv[1] + '.txt', 'w').write(' '.join(sys.argv[1:]))",
               "{job}", "{word}", "{evidence}"]
    hook_bad = [py, "-c", "import sys; sys.exit(4)"]
    q = write_queue(home, "hook", {"name": "hook", "width": 2, "load_max": 1000, "closed": True,
                                   "jobs": [{"brief": brief(home, "good", sleep=1), "on_end": hook_ok},
                                            {"brief": brief(home, "bad", sleep=1), "on_end": hook_bad},
                                            {"brief": brief(home, "odd", sleep=1), "on_end": "sh judge.sh"}]})
    rc, out, rows = run(home, q)
    check("on_end: ONEND started after END", "ONEND good started" in out and out.index("END good") < out.index("ONEND good started"), out)
    check("on_end: ONEND ok when the hook exits 0", "ONEND good ok" in out, out)
    path = os.path.join(home, "hook-good.txt")
    got = open(path).read() if os.path.exists(path) else ""
    check("on_end: {job} {word} {evidence} filled in, cwd the kit home",
          got == "good ok /nonexistent/evidence/good/20260101T000000Z", got)
    check("on_end: a failing hook gives ONEND failed with its code", "ONEND bad failed (4), see bad.on_end.log" in out, out)
    check("on_end: a string hook is skipped, never run through a shell", "ONEND odd skipped: on_end is not an argv list" in out, out)
    check("on_end: DRAINED waits for running hooks", "DRAINED" in out and out.index("ONEND good ok") < out.index("DRAINED"), out)
    odd_start = next((r["t"] for r in rows if r["job"] == "odd" and r["what"] == "start"), None)
    hook_done = os.path.getmtime(path) if os.path.exists(path) else 0
    check("on_end: the hook does not hold up the next start", odd_start is not None and odd_start < hook_done,
          (odd_start, hook_done))
    check("on_end: exit 0", rc == 0, rc)
    shutil.rmtree(home)


def t_bad_name():
    home = setup()
    q = write_queue(home, "bad", {"name": "Bad Name!", "jobs": []})
    rc, out, _ = run(home, q)
    check("bad pipeline name refused (exit 2)", rc == 2 and "bad pipeline name" in out, out)
    shutil.rmtree(home)


if __name__ == "__main__":
    for t in (t_units, t_width_refill, t_after, t_stop, t_stop_words, t_result_words_no_stop, t_done_client_stuck,
              t_refused, t_flags, t_load_max, t_clean, t_queue_edit, t_after_wave, t_gate, t_on_end, t_bad_name):
        print("--", t.__name__)
        t()
    print("pipeline tests: %s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS))))
    sys.exit(1 if FAILS else 0)
