#!/usr/bin/env python3
"""Test the test of a drafter job at once, without the controller. Meant as a pipeline on_end hook:

    python3 -I swarm-bridge/judge_draft.py [--profile NAME] REPO PROJECT_DIR OUT {job} {evidence}

REPO         the real project (read only)
PROJECT_DIR  the project folder's name inside the job folder (jobs/<job>/<PROJECT_DIR>/)
OUT          where the judge copy and the verdict go (a controller scratch folder; never inside swarm-job)
--profile    the commands to use (judge_common.py; default kit.config.json judge.profile, else "rust")

The drafter writes jobs/<job>/JUDGE.json next to STEP.md. It names what to run, never how:
    {"package": "my-crate", "test": "acceptance_fix_x",        # the package and the acceptance test
     "dsn_env": "TEST_DSN",                                        # optional: the variable the test reads its DSN from
     "mutants": [{"name": "...", "file": "src/x.rs", "from": "exact text", "to": "broken text"}, ...]}
A mutant's file may be given with or without the PROJECT_DIR/ prefix.

Steps: copy REPO without version control, secret-bearing files and build output; put every file the drafter wrote
(ALLOWED lines of changes.txt) on top; warm the build folder from REPO; then, each test on a fresh database of the
throwaway test database (testdb.sh, no password):
  1. the acceptance test on the drafter's own implementation, twice: must pass both times;
  2. each mutant applied alone to that implementation: the test must fail (CAUGHT); the file is restored after.
Writes OUT/<job>/judge.json and judge.md (OUT/<job>-HHMMSS when OUT/<job> exists), sweeps its databases, prints one
VERDICT line. Exit 0: reference passes twice and every applied mutant is caught. 1: anything else (read judge.md).
2: bad call. Reads no secret, writes nothing in REPO or swarm-job, never touches a real database.
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge_common as jc


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--profile")
    ap.add_argument("repo"); ap.add_argument("project"); ap.add_argument("out_root")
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
    v = {"job": a.job, "evidence": a.evidence, "files": [], "reference": [], "mutants": []}

    def finish(code, line):
        v["verdict"] = line
        json.dump(v, open(os.path.join(out, "judge.json"), "w"), indent=1)
        md = ["# Judge of %s" % a.job, "", line, "", "Files from the drafter:"] + ["- " + f for f in v["files"]]
        md += ["", "Reference runs: " + ", ".join(v["reference"]), "", "| mutant | result |", "|---|---|"]
        md += ["| %s | %s |" % (m["name"], m["result"]) for m in v["mutants"]]
        open(os.path.join(out, "judge.md"), "w").write("\n".join(md) + "\n")
        print(line)
        return code

    for f in ("STEP.md", "JUDGE.json"):
        if os.path.isfile(os.path.join(jobdir, f)):
            with open(os.path.join(jobdir, f), "rb") as src, open(os.path.join(out, f), "wb") as dst:
                dst.write(src.read())
    try:
        spec = json.load(open(os.path.join(jobdir, "JUDGE.json")))
        pkg, test = spec["package"], spec["test"]
        mutants = spec.get("mutants", [])
        dsn_env = spec.get("dsn_env", "TEST_DSN")
        assert isinstance(pkg, str) and isinstance(test, str) and jc.NAME.fullmatch(pkg) and jc.NAME.fullmatch(test)
        assert isinstance(dsn_env, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", dsn_env) and isinstance(mutants, list)
    except (OSError, ValueError, KeyError, AssertionError, TypeError) as e:
        return finish(1, "VERDICT NO-JUDGE-SPEC: JUDGE.json missing or invalid (%s)" % type(e).__name__)

    jc.make_copy(a.repo, judge, prof)
    files = jc.take_worker_files(a.evidence, a.job, a.project, jobdir, judge)
    if files is None:
        return finish(1, "VERDICT ERROR: no changes.txt in the evidence folder")
    v["files"] = files
    if not files:
        return finish(1, "VERDICT ERROR: the drafter wrote no project file")
    jc.warm(a.repo, judge, prof)
    env = jc.env_for(prof, judge)
    vals = {"package": pkg, "test": test, "judge": judge}
    db = jc.TestDB("judge_" + re.sub(r"[^a-z0-9]", "_", a.job)[:40] + "_", judge, prof)

    def build():
        return jc.sh(jc.fill(prof["build"], vals), cwd=judge, env=env, timeout=900) if prof.get("build") else (0, "")

    def run_test():
        dsn, err = db.new()
        if not dsn:
            return "DB-ERROR", err
        code, txt = jc.sh(jc.fill(prof["test"], vals), cwd=judge, env=dict(env, **{dsn_env: dsn}),
                          timeout=jc.TEST_TIMEOUT)
        if code == 124:
            jc.stop_strays(judge)
        return ("pass" if code == 0 else "timeout" if code == 124 else "fail"), txt

    try:
        code, txt = build()
        if code:
            open(os.path.join(out, "build.log"), "w").write(txt)
            return finish(1, "VERDICT NO-COMPILE: the drafter's implementation and test do not build (build.log)")
        for i in (1, 2):
            word, txt = run_test()
            v["reference"].append(word)
            open(os.path.join(out, "reference_%d.log" % i), "w").write(txt)
        if v["reference"] != ["pass", "pass"]:
            return finish(1, "VERDICT TEST-BUG: the acceptance test does not pass twice on the drafter's own "
                             "implementation (%s); fix the test before any coder starts" % "/".join(v["reference"]))
        proj = a.project.strip("/") + "/"
        for m in mutants:
            m = m if isinstance(m, dict) else {}
            entry = {"name": str(m.get("name", "?"))[:80]}
            rel = str(m.get("file", ""))
            if rel.startswith(proj):  # "<project>/src/x" and "src/x" mean the same file
                rel = rel[len(proj):]
            path = os.path.join(judge, rel)
            if not (rel and not os.path.isabs(rel) and ".." not in rel.split("/") and os.path.isfile(path)):
                entry["result"] = "NOT-APPLIED (no such file)"
            else:
                orig = open(path, encoding="utf-8").read()
                frm = m.get("from")
                if not isinstance(frm, str) or not frm or frm not in orig:
                    entry["result"] = "NOT-APPLIED (text not found)"
                else:
                    try:
                        open(path, "w", encoding="utf-8").write(orig.replace(frm, str(m.get("to", "")), 1))
                        if build()[0]:
                            entry["result"] = "NO-COMPILE"
                        else:
                            word, _ = run_test()
                            entry["result"] = {"pass": "missed", "fail": "CAUGHT",
                                               "timeout": "CAUGHT (timeout)"}.get(word, word)
                    finally:
                        open(path, "w", encoding="utf-8").write(orig)
            v["mutants"].append(entry)
    finally:
        db.sweep()

    applied = [m for m in v["mutants"] if not m["result"].startswith(("NOT-APPLIED", "NO-COMPILE"))]
    caught = [m for m in applied if m["result"].startswith("CAUGHT")]
    ok = bool(applied) and len(caught) == len(applied)
    return finish(0 if ok else 1, "VERDICT %s: reference pass x2, mutants caught %d/%d (%d not applied or not "
                  "compiling)" % ("OK" if ok else "WEAK", len(caught), len(applied), len(v["mutants"]) - len(applied)))


if __name__ == "__main__":
    sys.exit(main())
