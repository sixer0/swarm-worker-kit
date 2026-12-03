#!/usr/bin/env python3
"""Judge a coder job at once, as a pipeline on_end hook:

    python3 -I swarm-bridge/judge_coder.py [--profile NAME] REPO PROJECT_DIR OUT HIDDEN_DIR {job} {evidence}

REPO, PROJECT_DIR, OUT and --profile as in judge_draft.py. HIDDEN_DIR is a controller scratch folder, never in
swarm-job or anywhere the worker reads. It holds JUDGE.json and the hidden test files, laid out as they go into the
project:
    HIDDEN_DIR/JUDGE.json   {"package": "my-crate", "test": "acceptance_x",      # the hidden acceptance test
                             "own_test": "x_own",                                 # optional: the coder's own test
                             "dsn_env": "TEST_DSN", "lint": true}                 # optional
    HIDDEN_DIR/files/<path under the project>                                     # e.g. files/tests/acceptance_x.rs

Builds a copy of REPO without version control, secret-bearing files and build output, puts every file the coder
wrote (ALLOWED lines of changes.txt) and then the hidden files on top, warms the build folder, and runs, each test on
a fresh database of the throwaway test database: the hidden test twice and the coder's own test twice; then, when
lint is true, the profile's fmt command on the coder's own files only (the hidden test is the controller's to format)
and its lint command. Rust profile: `rustfmt --check` on the coder's .rs files and `cargo clippy --all-targets
-D warnings`. Writes OUT/<job>/judge.json and judge.md. Exit 0 only when every run passes; 1 otherwise; 2 bad call.
Reads no secret; writes nothing in REPO or swarm-job.
"""
import argparse, json, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge_common as jc


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--profile")
    ap.add_argument("repo"); ap.add_argument("project"); ap.add_argument("out_root"); ap.add_argument("hidden")
    ap.add_argument("job"); ap.add_argument("evidence")
    a = ap.parse_args()
    jobdir = jc.job_folder(a.job)
    if not jobdir:
        print("VERDICT ERROR: no job folder for %r" % a.job)
        return 2
    try:
        prof = jc.profile(a.profile)
    except ValueError as e:
        print("VERDICT ERROR: %s" % e)
        return 2
    out = jc.out_folder(a.out_root, a.job)
    judge = os.path.join(out, "judge")
    v = {"job": a.job, "evidence": a.evidence, "files": [], "runs": []}

    def finish(code, line):
        v["verdict"] = line
        json.dump(v, open(os.path.join(out, "judge.json"), "w"), indent=1)
        md = ["# Judge of %s" % a.job, "", line, "", "Files from the coder:"] + ["- " + f for f in v["files"]]
        md += ["", "| run | result | log |", "|---|---|---|"] + ["| %s | %s | %s |" % tuple(r) for r in v["runs"]]
        open(os.path.join(out, "judge.md"), "w").write("\n".join(md) + "\n")
        print(line)
        return code

    try:
        spec = json.load(open(os.path.join(a.hidden, "JUDGE.json")))
        pkg, test, own = spec["package"], spec["test"], spec.get("own_test")
        dsn_env, lint = spec.get("dsn_env", "TEST_DSN"), spec.get("lint", True)
        assert jc.NAME.fullmatch(pkg) and jc.NAME.fullmatch(test) and (own is None or jc.NAME.fullmatch(own))
        assert re.fullmatch(r"[A-Z][A-Z0-9_]*", dsn_env)
    except (OSError, ValueError, KeyError, AssertionError, TypeError) as e:
        return finish(1, "VERDICT ERROR: HIDDEN_DIR/JUDGE.json missing or invalid (%s)" % type(e).__name__)

    jc.make_copy(a.repo, judge, prof)
    files = jc.take_worker_files(a.evidence, a.job, a.project, jobdir, judge)
    if files is None:
        return finish(1, "VERDICT ERROR: no changes.txt in the evidence folder")
    v["files"] = files
    if not files:
        return finish(1, "VERDICT ERROR: the coder wrote no project file")
    hidden_files = os.path.join(a.hidden, "files")
    for here, _, names in os.walk(hidden_files):
        for n in names:
            rel = os.path.relpath(os.path.join(here, n), hidden_files)
            os.makedirs(os.path.dirname(os.path.join(judge, rel)) or judge, exist_ok=True)
            shutil.copy(os.path.join(here, n), os.path.join(judge, rel))
    jc.warm(a.repo, judge, prof)
    env = jc.env_for(prof, judge)
    db = jc.TestDB("judgec_" + re.sub(r"[^a-z0-9]", "_", a.job)[:40] + "_", judge, prof)
    n = [0]

    def record(name, code, txt):
        n[0] += 1
        log = "%02d_%s.log" % (n[0], re.sub(r"[^A-Za-z0-9_]", "_", name))
        open(os.path.join(out, log), "w").write(txt)
        v["runs"].append([name, "pass" if code == 0 else "timeout" if code == 124 else "FAIL", log])

    def run_test(name):
        dsn, err = db.new()
        if not dsn:
            record(name, 1, "DB-ERROR\n" + err)
            return
        code, txt = jc.sh(jc.fill(prof["test"], {"package": pkg, "test": name, "judge": judge}), cwd=judge,
                          env=dict(env, **{dsn_env: dsn}), timeout=jc.TEST_TIMEOUT)
        if code == 124:
            jc.stop_strays(judge)
        record(name, code, txt)

    vals = {"package": pkg, "test": test, "judge": judge}
    try:
        if prof.get("build"):
            code, txt = jc.sh(jc.fill(prof["build"], vals), cwd=judge, env=env, timeout=900)
            record("build", code, txt)
            if code:
                return finish(1, "VERDICT NO-COMPILE: the coder's code with the hidden test does not build")
        for t in [test, test] + ([own, own] if own else []):
            run_test(t)
        if lint:
            ext = tuple(prof.get("fmt_ext") or ())
            mine = [f for f in files if ext and f.endswith(ext)]
            if prof.get("fmt") and mine:
                record("fmt", *jc.sh(jc.fill(prof["fmt"], vals, mine), cwd=judge, env=env, timeout=300))
            if prof.get("lint"):
                record("lint", *jc.sh(jc.fill(prof["lint"], vals), cwd=judge, env=env, timeout=900))
    finally:
        db.sweep()
    bad = [r for r in v["runs"] if r[1] != "pass"]
    if bad:
        return finish(1, "VERDICT FAIL: %s" % ", ".join("%s %s" % (r[0], r[1]) for r in bad))
    return finish(0, "VERDICT OK: hidden test pass x2%s%s" % (", own test pass x2" if own else "",
                                                               ", fmt and lint clean" if lint else ""))


if __name__ == "__main__":
    sys.exit(main())
