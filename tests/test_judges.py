#!/usr/bin/env python3
"""Offline test of judge_draft.py and judge_coder.py: a tiny Python project judged with a "py" profile from
kit.config.json, and testdb.sh against a fake docker and psql (no container, no cargo). Run: python3 -I tests/test_judges.py"""
import json, os, shutil, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> %s" % (detail,)))
    if not cond:
        FAILS.append(name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


T = os.path.realpath(tempfile.mkdtemp(prefix="kit-judge-"))
H, B, LOG = os.path.join(T, "home"), os.path.join(T, "bin"), os.path.join(T, "calls.log")
os.makedirs(os.path.join(H, "swarm-bridge"))
for f in ("kitconf.py", "judge_common.py", "judge_draft.py", "judge_coder.py", "testdb.sh", "testdb.compose.yml"):
    shutil.copy(os.path.join(REPO, "tools", f), os.path.join(H, "swarm-bridge"))
write(os.path.join(B, "psql"), '#!/bin/sh\necho "psql $*" >> "$FAKE_LOG"\n'
      'case "$*" in *"select datname"*) echo judge_x_1;; esac\nexit 0\n')
write(os.path.join(B, "docker"), '#!/bin/sh\necho "docker $*" >> "$FAKE_LOG"\nexit 0\n')
os.chmod(os.path.join(B, "psql"), 0o755)
os.chmod(os.path.join(B, "docker"), 0o755)
write(os.path.join(H, "kit.config.json"), json.dumps({"judge": {"profile": "py", "ignore": ["secrets.toml"], "profiles": {"py": {
    "build": None,
    "test": [PY, "tests/{test}.py"],
    "fmt": [PY, "-c", "import sys; print('FMT', *sys.argv[1:])", "{files}"],
    "fmt_ext": [".py"],
    "lint": [PY, "-m", "py_compile", "calc.py"],
    "env": {"JUDGE_COPY": "{judge}"}, "warm": None, "ignore": ["__pycache__"], "migrations": None}}}}))

TEST_SRC = ("import os, sys\nsys.path.insert(0, os.getcwd())\nfrom calc import add\n"
            "assert os.environ['TEST_DSN'].startswith('postgresql://swarm@127.0.0.1:5435/judge'), os.environ.get('TEST_DSN')\n"
            "assert 'PGPASSWORD' not in os.environ\n"
            "assert add(2, 3) == %d\nprint('ok')\n")

# The real project: buggy add, a secret-bearing .env and config file that must never reach a judge copy.
R = os.path.join(T, "repo")
write(os.path.join(R, "calc.py"), "def add(a, b):\n    return a - b\n")
write(os.path.join(R, ".env"), "PGPASSWORD=not-for-judges\n")
write(os.path.join(R, "secrets.toml"), "token = 'x'\n")
write(os.path.join(R, "tests", "__init__.py"), "")


def job(jid, files, judge_json=None):
    d = os.path.join(H, "swarm-job", "jobs", jid)
    for rel, text in files.items():
        write(os.path.join(d, "proj", rel), text)
    if judge_json is not None:
        write(os.path.join(d, "JUDGE.json"), json.dumps(judge_json))
    ev = os.path.join(T, "evidence", jid)
    lines = ['ALLOWED ADDED file "jobs/%s/proj/%s"' % (jid, rel) for rel in files]
    lines += ['OUTSIDE CHANGED file "../elsewhere.py"', 'ALLOWED ADDED file "jobs/%s/proj/../escape.py"' % jid]
    write(os.path.join(ev, "changes.txt"), "\n".join(lines) + "\n")
    return ev


def run(tool, *args, profile=None):
    open(LOG, "w").close()
    env = dict(os.environ, PATH=B + os.pathsep + os.environ.get("PATH", ""), FAKE_LOG=LOG,
               SWARM_TESTDB_PSQL_DIRS="", PGPASSWORD="must-be-dropped")
    env.pop("SWARM_WORKER_HOME", None)
    argv = [PY, "-I", os.path.join(H, "swarm-bridge", tool)] + (["--profile", profile] if profile else []) + list(args)
    r = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=300)
    return r.returncode, r.stdout + r.stderr, open(LOG).read()


OUT = os.path.join(T, "out")
GOOD = "def add(a, b):\n    return a + b\n"
MUTANTS = [{"name": "minus", "file": "calc.py", "from": "a + b", "to": "a - b"},
           {"name": "with project prefix", "file": "proj/calc.py", "from": "a + b", "to": "a * b"},
           {"name": "text not there", "file": "calc.py", "from": "a / b", "to": "a"},
           {"name": "no such file", "file": "nope.py", "from": "a", "to": "b"}]

# judge_draft: a good draft
ev = job("calc-spec-coder-1", {"calc.py": GOOD, "tests/acceptance_calc.py": TEST_SRC % 5},
         {"package": "calc", "test": "acceptance_calc", "dsn_env": "TEST_DSN", "mutants": MUTANTS})
rc, out, calls = run("judge_draft.py", R, "proj", OUT, "calc-spec-coder-1", ev)
d = os.path.join(OUT, "calc-spec-coder-1")
check("draft: reference twice, applied mutants caught -> exit 0", rc == 0 and
      "VERDICT OK: reference pass x2, mutants caught 2/2 (2 not applied or not compiling)" in out, out)
res = {m["name"]: m["result"] for m in json.load(open(os.path.join(d, "judge.json")))["mutants"]} if os.path.exists(d) else {}
check("draft: a mutant path with the project prefix is applied", res.get("with project prefix") == "CAUGHT", res)
check("draft: text not found / missing file are NOT-APPLIED", res.get("text not there", "").startswith("NOT-APPLIED")
      and res.get("no such file", "").startswith("NOT-APPLIED"), res)
check("draft: the mutated file is restored", open(os.path.join(d, "judge", "calc.py")).read() == GOOD)
check("draft: only the worker's ALLOWED files are taken", sorted(json.load(open(os.path.join(d, "judge.json")))["files"])
      == ["calc.py", "tests/acceptance_calc.py"])
check("draft: .env and configured secret files never reach the judge copy",
      not os.path.exists(os.path.join(d, "judge", ".env")) and not os.path.exists(os.path.join(d, "judge", "secrets.toml")))
check("draft: judge.md written", os.path.isfile(os.path.join(d, "judge.md")))
check("draft: each test on a fresh database", calls.count("CREATE DATABASE judge_calc_spec_coder_1_") == 4, calls)
check("draft: its databases are swept at the end", "left(datname, 24) = 'judge_calc_spec_coder_1_'" in calls, calls)
check("draft: the real project is untouched", open(os.path.join(R, "calc.py")).read().endswith("a - b\n"))
rc2, out2, _ = run("judge_draft.py", R, "proj", OUT, "calc-spec-coder-1", ev)
again = [n for n in os.listdir(OUT) if n.startswith("calc-spec-coder-1-")]
check("draft: a second judge of the same job gets a timestamped folder", rc2 == 0 and len(again) == 1, os.listdir(OUT))

ev = job("calc-weak-coder-1", {"calc.py": GOOD, "tests/acceptance_calc.py": TEST_SRC % 5},
         {"package": "calc", "test": "acceptance_calc", "mutants": [{"name": "swap", "file": "calc.py", "from": "a + b", "to": "b + a"}]})
rc, out, _ = run("judge_draft.py", R, "proj", OUT, "calc-weak-coder-1", ev)
check("draft: a surviving mutant gives WEAK, exit 1", rc == 1 and "VERDICT WEAK" in out and "caught 0/1" in out, out)

ev = job("calc-bug-coder-1", {"calc.py": GOOD, "tests/acceptance_calc.py": TEST_SRC % 6},
         {"package": "calc", "test": "acceptance_calc", "mutants": MUTANTS})
rc, out, _ = run("judge_draft.py", R, "proj", OUT, "calc-bug-coder-1", ev)
check("draft: a test that fails on the drafter's own code is TEST-BUG", rc == 1 and "VERDICT TEST-BUG" in out, out)

ev = job("calc-nospec-coder-1", {"calc.py": GOOD}, {"package": "calc; rm -rf /", "test": "x"})
rc, out, _ = run("judge_draft.py", R, "proj", OUT, "calc-nospec-coder-1", ev)
check("draft: a JUDGE.json with a bad package name is refused", rc == 1 and "NO-JUDGE-SPEC" in out, out)
rc, out, _ = run("judge_draft.py", R, "proj", OUT, "calc-spec-coder-1", ev, profile="nosuch")
check("draft: an unknown profile is a bad call (exit 2)", rc == 2 and "unknown judge profile" in out, out)
rc, out, _ = run("judge_draft.py", R, "proj", OUT, "no-such-job-1", ev)
check("draft: an unknown job is a bad call (exit 2)", rc == 2 and "no job folder" in out, out)

# judge_coder
HID = os.path.join(T, "hidden")
write(os.path.join(HID, "JUDGE.json"), json.dumps({"package": "calc", "test": "hidden_calc", "own_test": "calc_own"}))
write(os.path.join(HID, "files", "tests", "hidden_calc.py"), TEST_SRC % 5)
ev = job("calc-fix-coder-1", {"calc.py": GOOD, "tests/calc_own.py": TEST_SRC % 5})
rc, out, calls = run("judge_coder.py", R, "proj", OUT, HID, "calc-fix-coder-1", ev)
d = os.path.join(OUT, "calc-fix-coder-1")
check("coder: hidden x2, own x2, fmt and lint -> exit 0", rc == 0 and
      "VERDICT OK: hidden test pass x2, own test pass x2, fmt and lint clean" in out, out)
runs = [r[0] for r in json.load(open(os.path.join(d, "judge.json")))["runs"]] if os.path.isdir(d) else []
check("coder: run order", runs == ["hidden_calc", "hidden_calc", "calc_own", "calc_own", "fmt", "lint"], runs)
fmt_log = open(os.path.join(d, "05_fmt.log")).read() if os.path.exists(os.path.join(d, "05_fmt.log")) else ""
check("coder: fmt sees the coder's files only, not the hidden test",
      "calc.py" in fmt_log and "calc_own.py" in fmt_log and "hidden_calc" not in fmt_log, fmt_log)
check("coder: the hidden test is put into the judge copy", os.path.isfile(os.path.join(d, "judge", "tests", "hidden_calc.py")))
check("coder: databases swept", "left(datname, 24) = 'judgec_calc_fix_coder_1_'" in calls, calls)
ev = job("calc-bad-coder-1", {"calc.py": "def add(a, b):\n    return a * b\n", "tests/calc_own.py": "print('ok')\n"})
rc, out, _ = run("judge_coder.py", R, "proj", OUT, HID, "calc-bad-coder-1", ev)
check("coder: failing hidden test gives VERDICT FAIL, exit 1", rc == 1 and "VERDICT FAIL: hidden_calc FAIL, hidden_calc FAIL" in out, out)

shutil.rmtree(T)
print("judge tests: %s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS))))
sys.exit(1 if FAILS else 0)
