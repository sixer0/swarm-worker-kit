#!/usr/bin/python3
"""Give Swarm one job and collect evidence.
Run: python3 -I -W ignore swarm-bridge/dispatch.py BRIEF.md [--agent build|swarm-coder] [--model thinker|worker|worker-fast]
     [--project NAME] [--task TEXT] [--timeout MIN] [--no-retry] [--dry-run]
Exit: 0 job ended, every change ALLOWED, path watch clean (never proof that the work is correct); 1 otherwise;
2 refused; 3 autonomous mode is not on (the user decides); 4 hang (nothing is stopped or restarted)."""
import argparse, collections, datetime, hashlib, json, os, re, stat, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf

CFG = kitconf.load()
AGENT_LABEL = dict(CFG["profiles"])  # profile -> label in the session title
HEADINGS = ["## " + h for h in ("GOAL", "INPUTS", "ALLOWED PATHS", "FORBIDDEN", "SKILLS TO LOAD", "STEPS", "DONE MEANS", "REPORT")]
FIELDS = ["STATUS:", "FILES CHANGED:", "CHECKS RUN:", "QUESTIONS:", "UNSURE:"]
ENV = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR", "TERM") if k in os.environ}
BAD = ("unreadable", "vanished")

def sections(text):
    lines = text.split("\n")  # not splitlines: a Unicode line break must not fake a heading
    if [l for l in lines if l.startswith("##")] != HEADINGS:
        raise ValueError("a heading is missing, repeated, added or out of order")
    at = [lines.index(h) for h in HEADINGS] + [len(lines)]
    return {h: "\n".join(lines[a + 1:b]) for h, a, b in zip(HEADINGS, at, at[1:])}

def check_paths(body, job, root):
    found = []
    for line in filter(None, body.split("\n")):
        p = line[2:] if line.startswith("- ") else ""
        if p == "none":
            continue
        parts, at = p.split("/"), root
        if not (p.isascii() and p.isprintable()) or {"", ".", ".."} & set(parts) or ".git" in p.lower().split("/"):
            raise ValueError("bad path line (absolute, '..', folder form, odd characters): " + json.dumps(line))
        if parts[:2] != ["jobs", job] or len(parts) < 3:
            raise ValueError("path not under jobs/%s/: %s" % (job, json.dumps(p)))
        for part in parts:
            at = os.path.join(at, part)
            if os.path.islink(at):
                raise ValueError("path goes through a symlink: " + json.dumps(p))
        if os.path.isdir(at):
            raise ValueError("path is a folder: " + json.dumps(p))
        found.append(p)
    return set(found)

# Brief lint. Both BLOCKED results of one 85-job project came from briefs Swarm's guard was bound to refuse.
RUN_SCRIPT = re.compile(r"(?:^|[\s`(;&|])(?:(?:ba|z)?sh\s+(?:-[a-z]+\s+)*[\w./-]+\.sh\b|\./[\w./-]+\.sh\b)")
NEGATED = re.compile(r"\b(never|do not|don't|not run|controller runs?)\b", re.I)
# A literal password in a URL. Placeholders ({X}, ${X}, $X, <X>, [hidden:X]) are not passwords and pass.
PASSWORD_DSN = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@'\"`]+:(?![{$<\[])[^\s/@'\"`{}$<>]+@")

def lint_brief(got, root, files):
    """Refuse what Swarm is bound to refuse; warn about what it may refuse.
    Swarm refuses to run a shell script in autonomous mode, so STEPS must not ask for one (the controller runs it).
    Swarm shows a secret it reads as [hidden:NAME] and refuses any write that would contain that placeholder (a job
    whose input carried an example DSN with a password could not write the config file it was asked for), so the
    brief must hold no literal password. Job files only warn: Swarm does not hide every password-shaped string (short
    fakes were written fine in 7 jobs), but a hidden one stops the job, so the controller decides."""
    for line in got["## STEPS"].split("\n"):
        if RUN_SCRIPT.search(line) and not NEGATED.search(line):
            raise ValueError("STEPS make the worker run a shell script, which Swarm refuses in autonomous mode; "
                             "the controller runs scripts: " + json.dumps(line.strip()[:160]))
    for name, body in got.items():
        if PASSWORD_DSN.search(body):
            raise ValueError("%s holds a URL with a literal password; Swarm hides it and refuses to write it" % name)
    warnings = []
    for rel in sorted(files):
        p = os.path.join(root, rel)
        if not os.path.isfile(p) or os.path.islink(p) or os.path.getsize(p) > 1048576:
            continue
        with open(p, encoding="utf-8", errors="replace") as fh:
            if PASSWORD_DSN.search(fh.read()):
                warnings.append("WARN: %s holds a URL with a literal password; if Swarm hides it, any write of that "
                                "value is refused; prefer a variable name or placeholder" % rel)
    return warnings

def check_brief(path, template, root):
    with open(path, "rb") as f:
        data = f.read(65537)
    if len(data) > 65536:
        raise ValueError("the brief is over 64 KB")
    text = data.decode("utf-8")  # a UnicodeDecodeError is a ValueError too
    job = re.fullmatch(r"JOB: ([a-z0-9][a-z0-9-]{0,63})", text.split("\n", 1)[0])
    if not job:
        raise ValueError("line 1 is not a valid JOB id")
    holes = re.findall(r"<<[A-Z0-9_]+>>", text)
    if holes:
        raise ValueError("placeholder left: " + holes[0])
    got = sections(text)
    with open(template, encoding="utf-8", newline="") as f:
        want = sections(kitconf.fill(f.read(), CFG))  # the test database port comes from kit.config.json
    for h in ("## FORBIDDEN", "## REPORT"):
        if got[h] != want[h]:
            raise ValueError(h + " differs from the template")
    inputs = check_paths(got["## INPUTS"], job.group(1), root)
    allowed = check_paths(got["## ALLOWED PATHS"], job.group(1), root)
    for w in lint_brief(got, root, inputs | allowed):
        print(w)
    return data, job.group(1), allowed

def entry(full):  # [kind, size, mode, sha256 or link target, hard links]
    try:
        st = os.lstat(full)
        if stat.S_ISLNK(st.st_mode):
            return ["link", 0, oct(st.st_mode), os.readlink(full), 0]
        if not stat.S_ISREG(st.st_mode):  # never open a pipe or device
            return ["dir" if stat.S_ISDIR(st.st_mode) else "special", 0, oct(st.st_mode), "", 0]
        with open(os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            return ["file", st.st_size, oct(st.st_mode), hashlib.sha256(f.read()).hexdigest(), st.st_nlink]
    except OSError as e:
        return ["vanished" if isinstance(e, FileNotFoundError) else "unreadable", 0, "", "", 0]

def manifest(root):
    out = {}
    failed = lambda e: out.update({os.path.relpath(e.filename, root): ["unreadable", 0, "", "", 0]})
    for here, dirs, files in os.walk(root, onerror=failed):
        for name in dirs + files:
            out[os.path.relpath(os.path.join(here, name), root)] = entry(os.path.join(here, name))
        if here == os.path.join(root, ".git"):
            dirs[:] = [d for d in dirs if d not in ("objects", "logs")]
    return out

def compare(a, b, allowed, job=None):
    rows = []
    for p in sorted(set(a) | set(b)):
        old, new = a.get(p), b.get(p)
        if old == new and new[0] not in BAD:
            continue
        # a deletion, link or hard link is never ALLOWED; a new folder is when it holds an allowed file
        good = new and (new[0] == "file" and new[4] == 1 and p in allowed or
                        not old and new[0] == "dir" and any(x.startswith(p + "/") for x in allowed))
        # Swarm's own housekeeping in the workspace: undo copies (.swarm/checkpoint) and its code index (graft/). Plain files
        # and folders only; shown, but not counted against the worker.
        own = p.split("/")[0] in (".swarm", "graft") and (new or old)[0] in ("file", "dir")
        # A change inside ANOTHER job's folder comes from a job running in parallel (the controller keeps its own shell out
        # of job folders). Shown and counted apart from OUTSIDE, which keeps meaning "outside every job folder".
        other = bool(job) and p.startswith("jobs/") and p != "jobs/" + job and not p.startswith("jobs/" + job + "/") and p != "jobs"
        mark = ("GIT-INTERNAL" if ".git" in p.lower().split("/") else "ALLOWED" if good else "SWARM-OWN" if own
                else "OTHER-JOB" if other else "OUTSIDE")
        what = "ADDED" if not old else "REMOVED" if not new else "CHANGED" if old != new else "UNREADABLE"
        rows.append("%s %s %s %s" % (mark, what, (new or old)[0], json.dumps(p)))
    return rows

def is_refusal(err):
    """A tool error that is Swarm's refusal, not a failure of the tool. "Not written:" and a "[hidden:NAME]" in the
    message are Swarm's secret filter: it refused a write that would contain a value it hid."""
    return bool(err.startswith(("This call did not run", "Not written:")) or "[hidden:" in err
                or re.search("reject|denied|refused|permission|not allowed", err, re.I))

CLAIM = re.compile(r"did not run|was refused|refused call|call was refused", re.I)
NOT_A_CLAIM = re.compile(r"\bno (tool )?call\b|\bnever\b|\bnot refused\b|\bnothing was refused\b", re.I)

def claims_refusal(status, report):
    """A BLOCKED or PARTIAL report with a line that says a call was refused (and does not deny it). Whether Swarm
    really refused is judged from the events and stderr, never from the report: in one wave 3 of 12 workers reported
    refusals while Swarm's own decision log said allow."""
    return status in ("BLOCKED", "PARTIAL") and any(
        CLAIM.search(line) and not NOT_A_CLAIM.search(line) for line in report.split("\n"))

def result_word(fell, report_ok, refused, calls_after, status, claimed, denied, ended, wrc, marks):
    if fell:
        return "WRONG PROFILE"
    if not report_ok:
        return "NO REPORT"
    if refused:
        return "REFUSAL IGNORED" if calls_after or status != "BLOCKED" else "REFUSED"
    if claimed and not denied:
        return "FALSE REFUSAL"  # the report claims a refusal no event shows; not a STOP word: the job is returned
    return "ok" if ended and not wrc and not (set(marks) - {"ALLOWED", "SWARM-OWN", "OTHER-JOB"}) else "CHECK"

def parse(ev):  # everything from Swarm is data; odd lines are kept in unknown_lines, never an error
    d = lambda x: x if isinstance(x, dict) else {}
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e15 else 0
    session, tools, texts, errors, unknown, tokens = None, {}, {}, [], [], collections.Counter()
    with open(os.path.join(ev, "events.jsonl"), encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f):
            try:
                e = d(json.loads(line))
            except (ValueError, RecursionError):
                e = {}
            part, kind = d(e.get("part")), e.get("type")
            if not session and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", str(e.get("sessionID", ""))):
                session = e["sessionID"]
            key, state, tok = str(part.get("id", n)), d(part.get("state")), d(part.get("tokens"))
            if kind == "tool_use":
                err, bad = str(state.get("error", "")), state.get("status") == "error"
                no = is_refusal(err)
                tools[key] = ("%.60s %.40s" % (part.get("tool"), state.get("status")),
                              "REFUSED" if bad and no else "ERROR" if bad else "", "%.60s: %.160s" % (part.get("tool"), err))
            elif kind == "text":
                texts[key] = (str(part.get("messageID")), str(part.get("text", "")))
            elif kind == "step_finish":
                for k, v in [("cache_" + k, v) for k, v in d(tok.pop("cache", 0)).items()] + list(tok.items()):
                    tokens[k[:40]] += num(v)
            elif kind == "error":
                errors.append(json.dumps(e.get("error"))[:300])
            elif kind not in ("step_start", "reasoning"):
                unknown.append(line[:300])
    with open(os.path.join(ev, "stderr.txt"), encoding="utf-8", errors="replace") as f:
        denied = [re.sub(r"\x1b\[[0-9;]*m", "", l).strip()[:300] for l in f if "auto-rejecting" in l]
    kinds = [k for _, k, _ in tools.values()]  # in order of appearance
    refused, failed = ([text for _, k, text in tools.values() if k == word] for word in ("REFUSED", "ERROR"))
    last = list(texts.values())[-1][0] if texts else ""
    final = "\n".join(t for m, t in texts.values() if m == last)
    lines = [l.rstrip() for l in final.strip().split("\n")]
    lead = next((i for i, l in enumerate(lines) if l.startswith("STATUS:")), 0)
    before, lines = lines[:lead], lines[lead:]  # text before STATUS is a form fault, not a missing report
    found = [l.split(":")[0] + ":" for l in lines if l.split(":")[0] + ":" in FIELDS]  # "QUESTIONS: none" on one line is accepted
    return {"session_id": session, "tool_calls": collections.Counter(t for t, _, _ in tools.values()), "denied_permissions": denied,
            "refused": refused, "tool_errors": failed, "status": lines[0][8:] if lines[0].startswith("STATUS: ") else "",
            "calls_after_refusal": len(kinds) - kinds.index("REFUSED") - 1 if refused else 0, "error_events": errors,
            "tokens": tokens or None, "unknown_lines": unknown, "text_before_status": len(before), "report_fields_in_order":
            found == FIELDS and bool(re.fullmatch("STATUS: (DONE|BLOCKED|PARTIAL)", lines[0]))}, final

def run(*cmd):
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV, timeout=300)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as e:
        return -1, str(e)

def run_client(cmd, ev, limit):
    """Output goes straight to files and the client has its own session, so it survives this script and Ctrl-C."""
    out, err = os.path.join(ev, "events.jsonl"), os.path.join(ev, "stderr.txt")
    with open(os.path.join(ev, "brief.md"), "rb") as i, open(out, "xb") as o, open(err, "xb") as e:
        p = subprocess.Popen(cmd, stdin=i, stdout=o, stderr=e, env=ENV, start_new_session=True)
    seen = time.monotonic()
    with open(out, "rb") as o, open(err, "rb") as e:
        while True:
            rc = p.poll()
            if b"\n" in o.read() + e.read():
                seen = time.monotonic()
            if rc is not None or time.monotonic() - seen > limit:
                return rc, p.pid
            time.sleep(0.5)

# Models a job may ask for with --model: a tier name from kit.config.json "models", or one of its configured ids.
# Nothing else is passed to swarm run -m.
TIERS = ["thinker", "worker", "worker-fast"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("brief")
    ap.add_argument("--timeout", type=float, default=float(CFG.get("hang_minutes", 15)), help="minutes of silence before HANG")
    ap.add_argument("--agent", choices=sorted(AGENT_LABEL), default="build")
    ap.add_argument("--model", help="tier (%s) or a configured provider/model id; default: Swarm's own setting" % " | ".join(TIERS))
    ap.add_argument("--no-retry", action="store_true")
    ap.add_argument("--task", help="what the job does, in plain words; the Swarm session is titled '<task> · <agent> [<job id>]'")
    ap.add_argument("--project", default="unsorted", help="project name for the monitor: lower-case letters, digits and -")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--bridge-dir", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", args.project):
        ap.error("--project takes lower-case letters, digits and -, at most 41 characters")
    model = kitconf.model_id(args.model, CFG) if args.model else None
    if args.model and not model:
        ap.error("--model %r is not a tier or id set in kit.config.json \"models\" (%s)" % (args.model, os.path.join(kitconf.home(), "kit.config.json")))
    if not 0 < args.timeout < 1440 or args.bridge_dir and not (args.dry_run or os.environ.get("DISPATCH_TEST") == "1"):
        ap.error("bad --timeout, or --bridge-dir outside a test")
    bridge = os.path.realpath(args.bridge_dir or os.path.dirname(os.path.abspath(__file__)))
    root, at = os.path.join(os.path.dirname(bridge), "swarm-job"), lambda name: os.path.join(bridge, name)
    try:
        data, job, allowed = check_brief(args.brief, at("brief_template.md"), root)
    except (ValueError, OSError) as e:
        print("REFUSED: %s" % e)
        return 2
    task = " ".join((args.task or sections(data.decode("utf-8") if isinstance(data, bytes) else data)["## GOAL"].strip().split(". ")[0]).split())
    task = re.sub(r"[^\w .,:()/+'-]", "", task)[:80].rstrip(" .") or job
    title = "%s · %s [%s]" % (task, AGENT_LABEL[args.agent], job)
    cmd = ["/bin/sh", at("run_job.sh"), "--format", "json", "--title", title]
    if args.agent != "build":
        cmd += ["--agent", args.agent]
    if model:
        cmd += ["-m", model]
    if args.dry_run:
        print("DRY RUN ok, server not contacted. Manifest entries: %d\nALLOWED %s\nWOULD RUN %s" % (
            len(manifest(root)), json.dumps(sorted(allowed)), json.dumps(cmd)))
        return 0
    code, empty = attempt(bridge, root, cmd, data, job, allowed, args.timeout, project=args.project)
    if empty and not args.no_retry:  # one retry only: the result of the second run is final
        print("RETRY (empty report, no change, no refusal; first run %s)" % empty)
        code, _ = attempt(bridge, root, cmd, data, job, allowed, args.timeout, empty, project=args.project)
    return code

def attempt(bridge, root, cmd, data, job, allowed, minutes, retry_of=None, project="unsorted"):
    """One run in its own evidence folder. Returns the exit code, and the folder when one retry is allowed."""
    ws, at = os.path.dirname(bridge), lambda name: os.path.join(bridge, name)
    now = lambda: datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    time.sleep(1.1 if retry_of else 0)  # the folder name is the second: never the first run's folder
    ev = os.path.join(ws, "evidence", job, now())
    os.makedirs(ev)  # fails if this run's folder exists: evidence is never overwritten
    def save(name, text):
        with open(os.path.join(ev, name), "xb") as f:
            f.write(text.encode("utf-8", "replace") if isinstance(text, str) else text)
    save("brief.md", data)
    save("project.txt", project + "\n")
    rc, status = run("/bin/sh", at("autonomy.sh"), "status")
    save("autonomy.txt", status)
    if rc or not re.search(r"^Autonomous mode for this folder: on$", status, re.M):
        print("STOP: autonomous mode is not reported as on; the user decides. See %s/autonomy.txt" % ev)
        return 3, None
    # The CLI status hides it, but a state file changed by another Swarm process turns consent off for every call.
    mrc, mode = run(sys.executable, "-I", "-W", "ignore", at("mode_check.py"))
    save("mode.txt", mode)
    if mrc:
        print("STOP: Swarm reports an outside change to its state files (%s); consent is off for every call until the "
              "user confirms it in Swarm. See %s/mode.txt" % (mode.strip()[:200], ev))
        return 3, None
    tmp =tempfile.mkdtemp(prefix="dispatch-")
    snaps, hang = [os.path.join(tmp, n) for n in ("a.json", "b.json")], False
    watch = lambda *a: run(sys.executable, "-I", at("path_watch.py"), *a)
    try:
        rc, text = watch("snap", snaps[0])
        if rc:
            print("STOP: path_watch snap failed, job not started: " + json.dumps(text[:300]))
            return 1, None
        before, start = manifest(root), now()
        save("manifest_before.json", json.dumps(before))
        rc, pid = run_client(cmd, ev, minutes * 60)
        info, final = parse(ev)
        if rc is None:
            hang = True  # keep the first snapshot for a later diff
            text = "HANG session %s, client pid %d left running, nothing stopped. Evidence %s, snapshot %s" % (
                info["session_id"], pid, ev, snaps[0])
            save("hang.txt", text + "\n")
            print(text)
            return 4, None
        after = manifest(root)
        rows = compare(before, after, allowed, job)
        save("manifest_after.json", json.dumps(after))
        srtext = watch("snap", snaps[1])
        wrc, diff = watch("diff", *snaps, "--ignore", os.path.join(ws, "graft"), "--ignore", ev,
                                       # cargo's own crate cache and lock (Rust builds), and other jobs' evidence in parallel runs
                                       "--ignore", os.path.expanduser("~/.cargo"), "--ignore", os.path.dirname(os.path.dirname(ev)),
                                       "--ignore", os.path.join(ws, "pipeline"))  # pipeline.py's own event log if not srtext[0] else srtext
        save("changes.txt", "\n".join(rows + ["-- path watch, exit %d" % wrc, diff]))
        save("report.md", final)
        marks = collections.Counter(r.split()[0] for r in rows)
        ended = rc == 0 and bool(info["session_id"])
        with open(os.path.join(ev, "stderr.txt"), encoding="utf-8", errors="replace") as f:  # an unknown profile is not an error in Swarm
            fell = any("Falling back to default agent" in x for x in [f.read()] + info["unknown_lines"])
        info["agent_asked"], info["agent_fell_back"] = cmd[cmd.index("--agent") + 1] if "--agent" in cmd else "build", fell
        info["model_asked"] = cmd[cmd.index("-m") + 1] if "-m" in cmd else "default"
        report, no, more = info["report_fields_in_order"], len(info["refused"]), info["calls_after_refusal"]
        info["claimed_refusal"] = claims_refusal(info["status"], final)
        info.update(job_id=job, project=project, title=cmd[cmd.index("--title") + 1], start=start, end=now(), exit_code=rc, autonomy_status=status, changes=marks, watch_exit=wrc,
                    **({"retry_of": retry_of} if retry_of else {}))
        save("run.json", json.dumps(info, indent=1, sort_keys=True))
        word = result_word(fell, report, no, more, info["status"], info["claimed_refusal"], info["denied_permissions"],
                           ended, wrc, marks)
        print("JOB %s session %s client exit %s\nCHANGES %s, watch exit %d\nTOOLS %s\nDENIED %d, calls after refusal %d, tool errors %d, "
              "error events %d, unknown lines %d\nREPORT fields in order: %s, lines before STATUS %d\nEVIDENCE %s\nRESULT %s (not a verdict on the work)" % (
                  job, info["session_id"], rc, dict(marks), wrc, json.dumps(info["tool_calls"]), no + len(info["denied_permissions"]), more,
                  len(info["tool_errors"]), len(info["error_events"]), len(info["unknown_lines"]), report, info["text_before_status"], ev, word))
        again = word == "NO REPORT" and rc == 0 and not rows and not wrc and not no and not info["denied_permissions"] and not retry_of
        return 0 if word == "ok" else 1, ev if again else None
    finally:
        if not hang:
            for s in filter(os.path.exists, snaps):
                os.unlink(s)
            os.rmdir(tmp)

if __name__ == "__main__":
    sys.exit(main())
