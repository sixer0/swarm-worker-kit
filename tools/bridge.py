"""Read-only monitor for the Swarm job server. GET only, allowlisted, one folder only.
Run: python3 -I -W ignore swarm-bridge/bridge.py   then open http://127.0.0.1:<monitor.port> (default 47611)."""
import fnmatch, json, os, re, shlex, sys, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kitconf
CFG = kitconf.load()
HOME = kitconf.home()
JOB = os.path.realpath(os.path.join(HOME, "swarm-job"))
UP, PORT = kitconf.server_url(CFG), int(CFG["monitor"]["port"])
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def get(path):
    url = UP + path + ("&" if "?" in path else "?") + "directory=" + urllib.parse.quote(JOB, safe="")
    with OPENER.open(urllib.request.Request(url, headers={"Authorization": kitconf.basic_auth(CFG)}), timeout=10) as r:
        return json.load(r)

def soft(path, default):
    try: return get(path)
    except Exception as e: return {"error": str(e)} if default is None else default

# Read-only local files: the dispatcher's evidence (one folder per run) and Swarm's own gate record per session.
EVIDENCE = os.path.realpath(os.path.join(HOME, "evidence"))
PROJECT_RULES = os.path.realpath(os.path.join(HOME, "projects.json"))
GATE = kitconf.gate_dir(CFG)  # Swarm's own gate record per session; kit.config.json "gate_dir" or found in the usual places
RUN_KEYS = ("job_id", "start", "end", "status", "exit_code", "changes", "agent_asked", "agent_fell_back", "refused",
            "calls_after_refusal", "tool_calls", "tokens", "report_fields_in_order", "text_before_status", "watch_exit")

# Mission progress snapshots written by the controller (one JSON per mission). Read only, *.json in this one folder.
MISSIONS = os.path.realpath(os.path.join(HOME, "missions"))

def missions():
    out = []
    if not os.path.isdir(MISSIONS): return out
    for n in sorted(os.listdir(MISSIONS)):
        p = os.path.realpath(os.path.join(MISSIONS, n))
        if not n.endswith(".json") or os.path.dirname(p) != MISSIONS or not os.path.isfile(p) or os.path.getsize(p) > 2_000_000: continue
        try: out.append(json.load(open(p)))
        except Exception as e: out.append({"id": n, "title": n, "error": str(e)})
    return sorted(out, key=lambda m: m.get("updatedAt", ""), reverse=True)

FIELDS = ["STATUS:", "FILES CHANGED:", "CHECKS RUN:", "QUESTIONS:", "UNSURE:"]

def report_ok(path):
    """The dispatcher's current reading of a report: text before STATUS is a form fault, not a missing report."""
    lines = [l.rstrip() for l in open(path, encoding="utf-8", errors="replace").read().strip().split("\n")]
    lead = next((i for i, l in enumerate(lines) if l.startswith("STATUS:")), 0)
    lines = lines[lead:]
    found = [l.split(":")[0] + ":" for l in lines if l.split(":")[0] + ":" in FIELDS]
    first = lines[0] if lines else ""
    return found == FIELDS and bool(re.fullmatch("STATUS: (DONE|BLOCKED|PARTIAL)", first)), lead, first[8:].strip() if first.startswith("STATUS: ") else ""

def by_rule(job):
    """Project for a run that recorded none (runs from before --project): first matching rule in projects.json."""
    try: rules = json.load(open(PROJECT_RULES)).get("rules", [])
    except (OSError, ValueError): rules = []
    return next((p for pat, p in rules if fnmatch.fnmatchcase(job, pat)), "unsorted")

def project_of(d, job, recorded=None):
    if recorded: return recorded
    f = os.path.join(d, "project.txt")
    if os.path.exists(f):
        word = open(f).read().strip()
        if re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", word): return word
    return by_rule(job)

SWARM_OWN = re.compile(r'^OUTSIDE (\w+) (file|dir) "(\.swarm|graft)(/|")')

def changes(path):
    """Counts per mark from the dispatcher's manifest lines, with Swarm's own housekeeping (.swarm/, graft/) relabelled as
    SWARM-OWN the way dispatch.py does, so records written by older dispatch versions read the same as new ones."""
    counts, outside = {}, []
    job = os.path.basename(os.path.dirname(os.path.dirname(path)))   # evidence/<job>/<run>/changes.txt
    other = re.compile(r'^OUTSIDE (\w+) (file|dir) "jobs/(?!%s(/|"))' % re.escape(job))
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("-- path watch"): break
        line = line.strip()
        if not line: continue
        if SWARM_OWN.match(line): line = "SWARM-OWN" + line[len("OUTSIDE"):]
        if other.match(line): line = "OTHER-JOB" + line[len("OUTSIDE"):]   # a sibling job's folder (parallel run)
        mark = line.split(" ", 1)[0]
        counts[mark] = counts.get(mark, 0) + 1
        if mark == "OUTSIDE": outside.append(line[:200])
    return counts, outside

def runs():
    out, jobs = {}, {}
    for job in sorted(os.listdir(EVIDENCE)) if os.path.isdir(EVIDENCE) else []:
        top = os.path.join(EVIDENCE, job)
        for stamp in sorted(os.listdir(top)) if os.path.isdir(top) else []:
            d = os.path.join(top, stamp)
            if not os.path.isdir(d): continue
            try:
                jobs[job] = project_of(d, job)
                if os.path.exists(os.path.join(d, "run.json")):
                    r = json.load(open(os.path.join(d, "run.json")))
                    sid = r.get("session_id")
                    if not sid: continue
                    item = {k: r.get(k) for k in RUN_KEYS}
                    item["refused"] = len(r.get("refused") or [])
                    item["project"] = jobs[job] = project_of(d, job, r.get("project"))
                    rep = os.path.join(d, "report.md")
                    if os.path.exists(rep):
                        item["report_fields_in_order"], item["text_before_status"], word = report_ok(rep)
                        item["status"] = item["status"] or word
                    ch = os.path.join(d, "changes.txt")
                    if os.path.exists(ch):
                        item["changes"], item["outside"] = changes(ch)
                    else:
                        item["outside"] = []
                    out[sid] = item
                elif os.path.exists(os.path.join(d, "hang.txt")):
                    m = re.search(r"session (ses_[A-Za-z0-9]+)", open(os.path.join(d, "hang.txt")).read())
                    if m: out[m.group(1)] = {"job_id": job, "start": stamp, "hang": True, "project": jobs[job]}
            except Exception as e:
                out["error:" + job + "/" + stamp] = {"job_id": job, "error": str(e)[:200]}
    return out, jobs

GATE_KEYS = ("at", "type", "marker", "files", "permission", "patterns", "class", "category", "bypassed", "decision",
             "decidedBy", "via", "reason", "outcome")

def gate(sid):
    f = os.path.join(GATE, sid + ".jsonl")
    if not GATE or not os.path.exists(f): return []
    rows = []
    for line in open(f, encoding="utf-8", errors="replace"):
        try: d = json.loads(line)
        except ValueError: continue
        rows.append({k: d[k] for k in GATE_KEYS if k in d})
    return rows[-400:]

def mine(sid):
    return sid in [s["id"] for s in get("/session") if os.path.realpath(s.get("directory", "")) == JOB]

def state():
    r, jobs = runs()
    ses = [s for s in get("/session") if os.path.realpath(s.get("directory", "")) == JOB]
    return {"sessions": ses, "status": soft("/session/status", {}), "autonomy": soft("/autonomy/mode", None),
            "permissions": soft("/permission", []), "questions": soft("/question", []), "runs": r, "jobProjects": jobs,
            "readyCommand": "sh " + shlex.quote(os.path.join(HERE, "ready.sh"))}

class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                     ("X-Frame-Options", "DENY"),
                     ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'")):
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        # Host check stops other websites reaching this page by DNS rebinding.
        if self.headers.get("Host") not in ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT): return self.send(403, {"error": "host"})
        try:
            if self.path == "/": return self.send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html; charset=utf-8")
            if self.path == "/app.js": return self.send(200, open(os.path.join(HERE, "app.js"), "rb").read(), "text/javascript")
            if self.path == "/api/state": return self.send(200, state())
            if self.path == "/api/missions": return self.send(200, {"missions": missions()})
            m = re.fullmatch(r"/api/(session|gate)/(ses_[A-Za-z0-9]+)", self.path)
            if m:
                kind, sid = m.groups()
                if not mine(sid): return self.send(404, {"error": "not in job folder"})
                if kind == "gate": return self.send(200, {"gate": gate(sid)})
                return self.send(200, {"messages": get("/session/%s/message" % sid), "todo": soft("/session/%s/todo" % sid, [])})
            self.send(404, {"error": "not found"})
        except Exception as e: self.send(502, {"error": "%s: %s" % (type(e).__name__, e)})
    def log_message(self, *a): pass

print("bridge on http://127.0.0.1:%d  watching %s" % (PORT, JOB), flush=True)
ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
