# Read only: Swarm's own view of autonomous mode for swarm-job, including outside changes to its state files.
# Exit 0 = readable and no outside change, 3 = outside change (the user confirms it with ready.sh). Password never printed.
import json, os, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf
cfg = kitconf.load()
job = os.path.realpath(os.path.join(kitconf.home(), "swarm-job"))
req = urllib.request.Request(kitconf.server_url(cfg) + "/autonomy/mode?" + urllib.parse.urlencode({"directory": job}),
                             headers={"Authorization": kitconf.basic_auth(cfg)})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
d = json.load(opener.open(req, timeout=20))
print(json.dumps(d))
sys.exit(3 if d.get("externalChange") else 0)
