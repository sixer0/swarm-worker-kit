#!/usr/bin/env python3
"""Offline tests of dispatch.py's judgement and path_watch.py's labels. Feeds parse() made-up event files; never
contacts Swarm, never reads or writes the real kit home (SWARM_WORKER_HOME points at a temporary folder).
Covers: the result words (secret filter counts as a refusal, FALSE REFUSAL, DONE-CLIENT-STUCK, PROVIDER DOWN,
FORM FAULT, EMPTY, LENGTH STOP, NO REPORT), STATUS and its word on two lines, ECONNREFUSED, the step lint
(STEP_REFUSALS), the cheap manifest for other jobs, the ARTIFACT mark, and the path watch's NOISE and CLAIMED labels.
Run: python3 -I tests/test_result_words.py"""
import contextlib, io, json, os, re, shutil, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(REPO, "tools")
sys.path.insert(0, TOOLS)
sys.dont_write_bytecode = True
HOME_DIR = tempfile.mkdtemp(prefix="kit-words-home-")
os.environ["SWARM_WORKER_HOME"] = HOME_DIR  # no kit.config.json there: defaults
import dispatch  # noqa: E402
import path_watch  # noqa: E402

FAILS = []
TMP = tempfile.mkdtemp(prefix="kit-words-")


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> %s" % (detail,)))
    if not cond:
        FAILS.append(name)


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def write(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


REPORT = "STATUS: %s\nFILES CHANGED:\nnone\nCHECKS RUN:\n%s\nQUESTIONS:\nnone\nUNSURE:\n%s\n"


def tool_row(i, err=None, tool="bash"):
    state = {"status": "error", "error": err} if err else {"status": "completed"}
    return {"type": "tool_use", "part": {"id": "t%d" % i, "tool": tool, "state": state}}


def text_row(t):
    return {"type": "text", "part": {"id": "x", "messageID": "m1", "text": t}}


def finish_row(reason):
    return {"type": "step_finish", "part": {"reason": reason, "tokens": {"output": 10}}}


PROVIDER = {"type": "error", "error": {"name": "APIError", "data": {
    "message": "the model provider cannot be reached. Check your network connection.",
    "metadata": {"code": "provider_unreachable"}}}}


def word_of(rows, stderr="", ended=True, wrc=0, marks=None, client_stuck=False):
    """Write events.jsonl and stderr.txt, judge them the way attempt() does, return (result word, info, evidence dir)."""
    ev = tempfile.mkdtemp(dir=TMP)
    write(os.path.join(ev, "events.jsonl"), "\n".join(json.dumps(r) for r in rows) + "\n")
    write(os.path.join(ev, "stderr.txt"), stderr)
    info, final = dispatch.parse(ev)
    dispatch.add_judgement(info, final, ev)
    return dispatch.result_word(info, ended, wrc, marks or {"ALLOWED": 1}, False, client_stuck), info, ev


def judge(tool_errors, status, checks="not run", unsure="none", stderr=""):
    rows = [{"type": "step_start", "sessionID": "ses_test"}]
    rows += [tool_row(i, err, tool) for i, (tool, err) in enumerate(tool_errors)]
    rows.append(text_row(REPORT % (status, checks, unsure)))
    word, info, _ = word_of(rows, stderr)
    return word, info


# (a) the secret filter is a refusal
for err in ("Not written: the content holds [hidden:DB_PASSWORD]", "write failed: would write [hidden:API_TOKEN]",
            "This call did not run: the guard refused it"):
    word, info = judge([("write", err)], "BLOCKED", unsure="the write was refused: " + err)
    check("refusal: %r counts as REFUSED" % err[:40], word == "REFUSED" and len(info["refused"]) == 1, (word, info["refused"]))
word, _ = judge([("write", "Not written: [hidden:X]"), ("bash", "")], "BLOCKED")
check("refusal: a call after the secret filter is REFUSAL IGNORED", word == "REFUSAL IGNORED", word)
word, info = judge([("bash", "exit status 1: test failed")], "PARTIAL")
check("refusal: an ordinary tool error is not a refusal", info["refused"] == [] and len(info["tool_errors"]) == 1
      and word == "ok", (word, info))
for err in ("This call did not run. In autonomous mode Swarm does not delete", "Not written: jobs/x/a.env",
            "write blocked: [hidden:DB_PASSWORD]", "The user rejected permission to use this specific tool call."):
    check("is_refusal: %r" % err[:40], dispatch.is_refusal(err), err)

# (a2) a network tool's "connection refused" is a tool error, never a refusal (it used to be REFUSAL IGNORED)
word, info, _ = word_of([tool_row(1, "network unreachable (connection failed: ECONNREFUSED; host 127.0.0.1)"), tool_row(2),
                         text_row(REPORT % ("DONE", "not run", "none")), finish_row("stop")])
check("ECONNREFUSED is not a refusal", info["refused"] == [] and len(info["tool_errors"]) == 1 and word == "ok", (word, info["refused"]))
for err in ("EACCES: permission denied, open '/x'", "connection refused", "request was refused by the server (403)"):
    check("is_refusal: %r is a plain tool error" % err[:36], not dispatch.is_refusal(err), err)

# (b) FALSE REFUSAL: a claim in the report, no refused event, no denied permission
for status, line in (("BLOCKED", "cargo test did not run"), ("PARTIAL", "the last call was refused by the guard"),
                     ("BLOCKED", "refused call: sh ci.sh"), ("BLOCKED", "My call was refused, so I stopped")):
    word, _ = judge([("bash", "")], status, unsure=line)
    check("false refusal: %s with %r" % (status, line), word == "FALSE REFUSAL", word)
for line in ("no call was refused; cargo test did not run because the spec says the controller runs it",
             "I never had a call that was refused", "nothing was refused", "the command was not refused"):
    word, _ = judge([("bash", "")], "BLOCKED", unsure=line)
    check("not a claim: %r" % line[:40], word == "ok", word)
word, _ = judge([("bash", "")], "DONE", unsure="cargo test did not run")
check("false refusal needs STATUS BLOCKED or PARTIAL", word == "ok", word)
word, _ = judge([("bash", "This call did not run")], "BLOCKED", unsure="the call was refused")
check("a real refusal with the same claim stays REFUSED", word == "REFUSED", word)
word, _ = judge([("bash", "")], "BLOCKED", unsure="the call was refused",
                stderr="permission requested: bash; auto-rejecting\n")
check("a denied permission is a real refusal, not FALSE REFUSAL", word != "FALSE REFUSAL", word)
check("claims_refusal helper: claim", dispatch.claims_refusal("BLOCKED", "UNSURE:\nthe call was refused"))
check("claims_refusal helper: denial and DONE are no claim", not dispatch.claims_refusal("BLOCKED", "nothing was refused")
      and not dispatch.claims_refusal("DONE", "the call was refused"))

# (c) PROVIDER DOWN: an error event says so and no valid report came back
word, info, _ = word_of([tool_row(1), PROVIDER])
check("PROVIDER DOWN without a report", info["provider_down"] and word == "PROVIDER DOWN", word)
word, info, _ = word_of([PROVIDER, tool_row(1), text_row(REPORT % ("DONE", "not run", "none")), finish_row("stop")])
check("a passing provider error with a valid report is ok", info["provider_down"] and word == "ok", word)

# (d) STATUS: with its word on the next line is the same report
split = (REPORT % ("DONE", "not run", "none")).replace("STATUS: DONE", "STATUS:\nDONE", 1)
word, info, _ = word_of([tool_row(1), text_row(split), finish_row("stop")])
check("STATUS and its word on two lines is ok", info["status"] == "DONE" and info["report_fields_in_order"] and word == "ok",
      (word, info["status"]))
split_bad = (REPORT % ("DONE", "not run", "none")).replace("STATUS: DONE", "STATUS:\nREADY", 1)
check("STATUS on its own line with another word is FORM FAULT", word_of([tool_row(1), text_row(split_bad), finish_row("stop")])[0] == "FORM FAULT")

# (e) FORM FAULT, EMPTY, NO REPORT, LENGTH STOP
bad = "STATUS: DONE\nFILES CHECKS RUN:\nnone\nQUESTIONS:\nnone\nUNSURE:\nnone"
check("FORM FAULT: a STATUS line, labels off", word_of([tool_row(1), text_row(bad), finish_row("stop")])[0] == "FORM FAULT")
check("EMPTY: whitespace text", word_of([tool_row(1), text_row("   "), finish_row("stop")])[0] == "EMPTY")
check("EMPTY: no text at all", word_of([tool_row(1), finish_row("stop")])[0] == "EMPTY")
check("NO REPORT: text without a STATUS line", word_of([tool_row(1), text_row("I wrote the file."), finish_row("stop")])[0] == "NO REPORT")
check("LENGTH STOP: last step ended with length", word_of([tool_row(1), finish_row("length")])[0] == "LENGTH STOP")
check("a valid report wins over a length finish", word_of([text_row(REPORT % ("DONE", "not run", "none")), finish_row("length")])[0] == "ok")

# (f) DONE-CLIENT-STUCK: the watchdog fired after the session finished with a valid report
events = [tool_row(1), text_row(REPORT % ("DONE", "not run", "none")), finish_row("stop")]
word, info, ev = word_of(events, client_stuck=True)
check("finished_cleanly: stop and a valid report", dispatch.finished_cleanly(info, ev))
check("DONE-CLIENT-STUCK", word == "DONE-CLIENT-STUCK", word)
word, info, ev = word_of(events + [tool_row(2)])
check("a tool call after the finish is not finished_cleanly", not dispatch.finished_cleanly(info, ev))
word, info, ev = word_of([tool_row(1), text_row("STATUS: DONE"), finish_row("stop")])
check("no valid report is not finished_cleanly", not dispatch.finished_cleanly(info, ev))
word, _, _ = word_of(events, client_stuck=True, marks={"OUTSIDE": 1})
check("client stuck with an outside change is CHECK", word == "CHECK", word)
word, _, _ = word_of(events, client_stuck=True, wrc=1)
check("client stuck with a path watch difference is CHECK", word == "CHECK", word)
word, _, _ = word_of(events, marks={"ALLOWED": 1, "ARTIFACT": 3, "OTHER-JOB": 2})
check("ARTIFACT and OTHER-JOB marks keep ok", word == "ok", word)
word, _, _ = word_of(events, marks={"ARTIFACT": 3, "OUTSIDE": 1})
check("OUTSIDE next to ARTIFACT is CHECK", word == "CHECK", word)

# FALSE REFUSAL never stops the pipeline; the new words are judged by pipeline.py, not here
import pipeline  # noqa: E402
check("FALSE REFUSAL is not a pipeline STOP word", not "FALSE REFUSAL".startswith(pipeline.STOP_WORDS))
check("the clean-end words are not pipeline STOP words",
      not any(w.startswith(pipeline.STOP_WORDS) for w in ("DONE-CLIENT-STUCK", "FORM FAULT", "EMPTY", "LENGTH STOP", "NO REPORT")))


# (g) brief lint: the commands Swarm's guard refuses in autonomous mode (STEP_REFUSALS)
def brief(job, steps):
    t = dispatch.kitconf.fill(open(os.path.join(TOOLS, "brief_template.md"), encoding="utf-8").read())
    for a, b in (("<<JOB_ID>>", job), ("<<GOAL_ONE_TO_THREE_SENTENCES>>", "Do a small thing."), ("- <<INPUT_PATH_OR_NONE>>", "- none"),
                 ("<<ALLOWED_FILE>>", "out.txt"), ("<<SKILL_NAME_OR_NONE>>", "none"), ("<<OBSERVABLE_RESULT>>", "out.txt exists"),
                 ("<<CHECK_COMMAND_AND_EXPECTED_OUTPUT>>", "ls shows it")):
        t = t.replace(a, b)
    return re.sub(r"## STEPS\n(?:\d+\. .*\n)+", "## STEPS\n" + "".join("%d. %s\n" % (i + 1, s) for i, s in enumerate(steps)), t)


def lint(steps):
    root = tempfile.mkdtemp(dir=TMP)
    path = os.path.join(root, "brief.md")
    write(path, brief("lint-job", steps))
    try:
        return quiet(dispatch.check_brief, path, os.path.join(TOOLS, "brief_template.md"), root)[1], None
    except ValueError as e:
        return "", str(e)


for line in ("Run `python3 -c 'print(1)'`.", "Run python -I -W ignore -c \"import x\".", "Run `node -e 'x'`.", "Run `bun -e 'x'`.",
             "Run `bun run typecheck`.", "Run `bunx tsc`.", "Run `cargo test > log.txt`.", "Run `make 2> err.log`.",
             "Copy it with `cp a.txt $TMPDIR/a.txt`.", "cp x /var/folders/zz/x", "Run `grep -n TODO src`.", "Run `rg TODO`.",
             "Run `ls | sed 's/a/b/'`.", "awk '{print $1}' f"):
    _, err = lint([line])
    check("lint refuses: %s" % line, err is not None and "Swarm refuses" in err, err)
for line in ("Read the input with the read tool.", "Use the grep tool to find TODO lines.", "Run `cargo test 2>&1` and copy the output.",
             "Run `node_modules/.bin/tsgo --noEmit -p pkg`.", "Run `bun test test/a.test.ts`.",
             "Run `python3 -I -m pytest -q tests/test_a.py`.", "Run `cargo test 2>/dev/null`.",
             "Do not use `python3 -c`, `bun run` or shell `grep -n`; never redirect with `> log`."):
    out, err = lint([line])
    check("lint passes: %s" % line[:60], err is None and "WARN" not in out, (err, out))
_, err = lint(["Run `sh check.sh`."])
check("lint still refuses a shell script", err is not None and "run a shell script" in err, err)

# (h) the manifest hashes the own job folder, the other jobs only by size and mtime
root = tempfile.mkdtemp(dir=TMP)
write(root + "/jobs/j1/a.txt", "own")
write(root + "/jobs/j2/b.txt", "other")
write(root + "/jobs/j10/c.txt", "other too")
write(root + "/SWARM.md", "root")
m = dispatch.manifest(root, "j1")
check("manifest: own job file is hashed", re.fullmatch(r"[0-9a-f]{64}", m["jobs/j1/a.txt"][3]) is not None, m["jobs/j1/a.txt"])
check("manifest: a file outside jobs/ is hashed", re.fullmatch(r"[0-9a-f]{64}", m["SWARM.md"][3]) is not None)
check("manifest: other jobs by mtime, j1 is not a prefix match for j10",
      re.fullmatch(r"mtime:\d+", m["jobs/j2/b.txt"][3]) is not None and re.fullmatch(r"mtime:\d+", m["jobs/j10/c.txt"][3]) is not None)
check("manifest: size is kept for other jobs", m["jobs/j2/b.txt"][1] == 5)
check("manifest without a job hashes everything", re.fullmatch(r"[0-9a-f]{64}", dispatch.manifest(root)["jobs/j2/b.txt"][3]) is not None)

# (i) ARTIFACT: generated files in the own job folder; never tests, snapshots or other places
F = lambda n=1: ["file", 3, "0o100644", "abc", n]
DIR = ["dir", 0, "0o40755", "", 0]
LINK = ["link", 0, "0o120755", "/tmp/shared-node-modules", 0]


def marks(after, allowed=()):
    rows = dispatch.compare({}, after, set(allowed), "j1")
    return {json.loads(r.split(" ", 3)[3]): r.split()[0] for r in rows}


m = marks({"jobs/j1/__pycache__": DIR, "jobs/j1/__pycache__/m.cpython-313.pyc": F(), "jobs/j1/ui/dist": DIR, "jobs/j1/ui/dist/a.js": F(),
           "jobs/j1/.turbo/log": F(), "jobs/j1/coverage/x.json": F(), "jobs/j1/pkg/tsconfig.tsbuildinfo": F(),
           "jobs/j1/node_modules": LINK, "jobs/j1/out.txt": F()}, allowed={"jobs/j1/out.txt"})
check("ARTIFACT: the allowed file stays ALLOWED", m.pop("jobs/j1/out.txt") == "ALLOWED")
check("ARTIFACT: generated files in the own job folder", set(m.values()) == {"ARTIFACT"}, m)
m = marks({"jobs/j1/src/a.test.ts": F(), "jobs/j1/src/__snapshots__/a.snap": F(), "jobs/j1/tests/acceptance.rs": F(),
           "jobs/j1/test/dist/x.js": F(), "jobs/j1/dist/b.spec.js": F(), "jobs/j1/src/new.rs": F(), "jobs/j1/dist/hard": F(2),
           "jobs/j1/dist/link": LINK, "jobs/j1/x/node_modules": DIR})
check("ARTIFACT: tests, snapshots, new sources, hard links stay OUTSIDE", set(m.values()) == {"OUTSIDE"}, m)
m = marks({"jobs/j2/dist/a.js": F(), "__pycache__/x.pyc": F()})
check("ARTIFACT: another job is OTHER-JOB, a root folder is OUTSIDE", m == {"jobs/j2/dist/a.js": "OTHER-JOB", "__pycache__/x.pyc": "OUTSIDE"}, m)

# (j) path watch labels: NOISE and CLAIMED are listed, never counted; claims cannot hide watched places
base = tempfile.mkdtemp(dir=TMP)
home = os.path.realpath(os.path.join(base, "home"))
ws = os.path.join(home, "kit")
proj = os.path.join(home, "project")
wt = os.path.join(proj, "tools", "worktree")
for p in (ws + "/missions", ws + "/logs", ws + "/snaps", wt + "/src", home + "/.codex", home + "/.config/swarm", proj + "/docs"):
    os.makedirs(p)
write(home + "/.claude.json", "{}")
write(wt + "/src/a.ts", "a")
roots = os.path.join(base, "roots.json")
with open(roots, "w") as f:
    json.dump([{"path": ws, "recursive": True, "exclude": ["swarm-job"], "skip_out": True},
               {"path": home + "/.config/swarm", "recursive": True}, {"path": proj, "recursive": True},
               {"path": home, "recursive": False}], f)
claims = os.path.join(base, "claims.txt")
write(claims, wt + "\n")
counter = [0]


def snap():
    counter[0] += 1
    out = os.path.join(ws, "snaps", "s%d.json" % counter[0])
    quiet(path_watch.snap, out, roots)
    return out


def pdiff(a, b, claim_file=None):
    return quiet(path_watch.diff, a, b, [], claim_file, home=home, ws=ws)


a = snap()
write(home + "/.claude.json", '{"x": 1}')
write(home + "/.codex/history", "h")
write(ws + "/missions/m.json", "m")
write(ws + "/logs/server.log", "l")
write(proj + "/docs/.DS_Store", "d")
write(wt + "/src/a.ts", "changed by the controller")
write(wt + "/src/b.ts", "new")
b = snap()
rc, out = pdiff(a, b, claims)
check("path watch: NOISE and CLAIMED never count", rc == 0 and "DIFFERENCES 0" in out, out)
for needle in ('NOISE CHANGED file "%s/.claude.json"' % home, 'NOISE ADDED file "%s/missions/m.json"' % ws,
               'NOISE ADDED file "%s/docs/.DS_Store"' % proj, 'CLAIMED ADDED file "%s/src/b.ts"' % wt,
               'CLAIMED CHANGED file "%s/src/a.ts"' % wt):
    check("path watch lists: %s" % needle[:60], needle in out)
rc, out = pdiff(a, b)
check("path watch: without claims the worktree counts", rc == 1, out)

write(proj + "/graft/cache/old.md", "g")
write(proj + "/.graft/old.md", "g")
a = snap()
write(proj + "/graft/cache/x.md", "g")
write(proj + "/.graft/y.md", "g")
b = snap()
rc, out = pdiff(a, b)
check("path watch: a context-graph cache folder is NOISE", rc == 0 and 'NOISE ADDED file "%s/graft/cache/x.md"' % proj in out, out)
write(proj + "/graft/cache/z.md", "g")
write(proj + "/real.md", "r")
c = snap()
rc, out = pdiff(b, c)
check("path watch: a neighbour of the cache still counts", rc == 1 and 'ADDED file "%s/real.md"' % proj in out, out)

a = snap()
write(home + "/.codex/x", "noise")
write(home + "/.config/swarm/settings.json", "real")
b = snap()
rc, out = pdiff(a, b, claims)
check("path watch: Swarm's own config is never noise", rc == 1 and 'ADDED file "%s/.config/swarm/settings.json"' % home in out
      and 'NOISE ADDED file "%s/.config' % home not in out, out)

write(claims, "\n".join([proj, home, ws + "/logs", home + "/.config/swarm/x", "relative/x", "# comment", wt]) + "\n")
a = snap()
write(proj + "/docs/real2.md", "x")
write(wt + "/src/c.ts", "x")
b = snap()
rc, out = pdiff(a, b, claims)
check("path watch: claims cannot hide a watched root or Swarm's places",
      rc == 1 and out.count("NOTE claims line not applied") == 5 and 'CLAIMED ADDED file "%s/src/c.ts"' % wt in out, out)

a = snap()
write(wt + "/src/d.ts", "x")
b = snap()
write(claims, wt + "\n")
p = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "path_watch.py"), "diff", a, b, "--claims", claims],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                   env={"HOME": home, "PATH": "/usr/bin:/bin", "SWARM_WORKER_HOME": HOME_DIR})
check("path watch CLI accepts --claims", p.returncode == 0, p.stdout.decode()[-300:])

shutil.rmtree(HOME_DIR, ignore_errors=True)
shutil.rmtree(TMP, ignore_errors=True)
print("result word tests: %s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS))))
sys.exit(1 if FAILS else 0)
