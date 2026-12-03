#!/usr/bin/env python3
"""Offline test of tools/pipeline.py against a stub dispatcher: width, refill, after, STOP, queue edits mid-run,
model passthrough, after_wave commands. Needs no Swarm. Run: python3 -I tests/test_pipeline.py"""
import json, os, shutil, subprocess, sys, tempfile, time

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


def brief(home, job, sleep=1.0, word="ok"):
    with open(os.path.join(home, "briefs", job + ".md"), "w") as f:
        f.write("JOB: %s\nSLEEP %s\nRESULT %s\n" % (job, sleep, word))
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
    jobs = [{"brief": brief(home, "r1", sleep=1, word="REFUSED")},
            {"brief": brief(home, "long", sleep=4)},
            {"brief": brief(home, "later1", sleep=1)},
            {"brief": brief(home, "later2", sleep=1)}]
    q = write_queue(home, "stop", {"name": "stop", "width": 2, "load_max": 1000, "closed": False, "jobs": jobs})
    rc, out, rows = run(home, q)
    s = started(rows)
    check("STOP: line written after REFUSED", "STOP r1 ended REFUSED" in out, out)
    check("STOP: running job finished", any(r["job"] == "long" and r["what"] == "end" for r in rows), rows)
    check("STOP: no new start after it", "later1" not in s and "later2" not in s, s)
    check("STOP: DRAINED names the jobs not started", "not started: later1, later2" in out, out)
    check("STOP: exit 1", rc == 1, rc)
    shutil.rmtree(home)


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
                                  "jobs": [{"brief": brief(home, "r1", sleep=1, word="REFUSED")},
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


def t_bad_name():
    home = setup()
    q = write_queue(home, "bad", {"name": "Bad Name!", "jobs": []})
    rc, out, _ = run(home, q)
    check("bad pipeline name refused (exit 2)", rc == 2 and "bad pipeline name" in out, out)
    shutil.rmtree(home)


if __name__ == "__main__":
    for t in (t_width_refill, t_after, t_stop, t_queue_edit, t_after_wave, t_bad_name):
        print("--", t.__name__)
        t()
    print("pipeline tests: %s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS))))
    sys.exit(1 if FAILS else 0)
