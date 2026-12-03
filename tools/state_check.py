# A short read of the monitor's state (bridge.py must be running). Read only.
import json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf
B = "http://127.0.0.1:%d" % int(kitconf.load()["monitor"]["port"])
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
g = lambda p: json.load(opener.open(B + p, timeout=20))
d = g("/api/state")
print("sessions", len(d["sessions"]), "| status:", json.dumps(d["status"])[:700], "| permissions", len(d["permissions"]),
      "| questions", len(d["questions"]))
for s in sorted(d["sessions"], key=lambda s: s["time"]["created"])[-2:]:
    m = g("/api/session/" + s["id"])["messages"]
    print(s["id"], s.get("title"), "messages", len(m),
          [(x["info"].get("role"), x["info"].get("agent"), x["info"].get("modelID") or (x["info"].get("model") or {}).get("modelID"),
            json.dumps(x["info"].get("error"))[:200]) for x in m][-3:])
