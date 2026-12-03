# FOR THE USER TO RUN (ready.sh calls it), never the controller: tells the job server that you have seen the outside
# change to its state files. The server then reloads mode.json as it is on disk, so autonomous mode for swarm-job may
# read OFF afterwards; turn it on again with: sh swarm-bridge/autonomy.sh on   (you read the consent and type yes).
# The password is read from .password and never printed.
import json, os, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf
cfg = kitconf.load()
job = os.path.realpath(os.path.join(kitconf.home(), "swarm-job"))
auth = {"Authorization": kitconf.basic_auth(cfg)}
base, q = kitconf.server_url(cfg), "?" + urllib.parse.urlencode({"directory": job})
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
opener.open(urllib.request.Request(base + "/autonomy/confirm" + q, data=b"", method="POST", headers=auth), timeout=20).read()
print("confirmed; mode now:", json.dumps(json.load(opener.open(urllib.request.Request(base + "/autonomy/mode" + q, headers=auth), timeout=20))))
