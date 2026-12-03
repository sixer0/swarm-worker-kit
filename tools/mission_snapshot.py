"""Write a mission progress snapshot for the monitor's Missions page (controller tool, read by bridge.py).
Usage: python3 -I mission_snapshot.py ROWS.json NOTES_DIR [NOTES_DIR ...] --id ID --title TITLE --project NAME [--status S] [--findings F.json] [--note TEXT]
ROWS.json: list of {id, title, agent, model:{tier}, deps:["1:B", ...]} (the mission's rows).
Status per row comes from NOTES_DIR/row_<id>.md: its first line "# Row <id> ... — <status>" (done, needs-review, blocked, running); no note = pending.
Jobs per row: every job id of the form <task-words>-<coder|build|verifier>-<n>[-review<k>] named in that note.
Output: <kit home>/missions/<ID>.json (the folder bridge.py serves)."""
import argparse, datetime, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf
a = argparse.ArgumentParser(); a.add_argument("rows"); a.add_argument("notes", nargs="+"); a.add_argument("--id", required=True)
a.add_argument("--title", required=True); a.add_argument("--project", default=""); a.add_argument("--status", default="running")
a.add_argument("--findings"); a.add_argument("--note", default=""); x = a.parse_args()
rows = json.load(open(x.rows)); byid = {r["id"]: r for r in rows}
wave = {}
def w(i, seen=()):
    if i in wave: return wave[i]
    b = [d.split(":")[0] for d in byid[i].get("deps", []) if d.endswith(":B") and d.split(":")[0] in byid and d.split(":")[0] not in seen]
    wave[i] = 1 + max([w(d, seen + (i,)) for d in b], default=0); return wave[i]
JOB = re.compile(r"\b[a-z0-9]+(?:-[a-z0-9]+)*-(?:coder|build|verifier)-\d+(?:-review\d+)?\b")
out = []
for r in rows:
    st, jobs, note = "pending", [], ""
    for d in x.notes:
        p = os.path.join(d, "row_%s.md" % r["id"])
        if os.path.isfile(p):
            t = open(p).read(); first = t.splitlines()[0] if t else ""
            m = re.search(r"—\s*(done|needs-review|blocked|running)\b", first); st = m.group(1) if m else "running"
            base = JOB.findall(t); short = re.findall(r"(?<![a-z0-9])-(review\d+)\b", t)
            jobs = sorted(set(base) | {re.sub(r"-review\d+$", "", b) + "-" + k for b in base[:1] for k in short}); note = first.lstrip("# ").strip()
    out.append({"id": r["id"], "title": re.sub(r"^\[bp [^\]]+\] ", "", r["title"]), "status": st, "agent": r.get("agent", ""),
                "tier": (r.get("model") or {}).get("tier", ""), "wave": w(r["id"]), "jobs": jobs, "note": note})
snap = {"id": x.id, "title": x.title, "project": x.project, "status": x.status, "note": x.note,
        "updatedAt": datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"), "rows": out,
        "findings": json.load(open(x.findings)) if x.findings else []}
d = os.path.join(kitconf.home(), "missions"); os.makedirs(d, exist_ok=True)
p = os.path.join(d, x.id + ".json"); json.dump(snap, open(p + ".tmp", "w"), indent=1); os.replace(p + ".tmp", p)
c = {}; [c.__setitem__(r["status"], c.get(r["status"], 0) + 1) for r in out]; print(p, c)
