#!/usr/bin/env python3
"""A stub Swarm job server for the monitor test: answers the few GETs bridge.py makes, 401 without the password.
Run: python3 -I fake_swarm.py PORT PASSWORD_FILE USER"""
import base64, json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
port, pwfile, user = int(sys.argv[1]), sys.argv[2], sys.argv[3]
want = "Basic " + base64.b64encode(("%s:%s" % (user, open(pwfile).read().strip())).encode()).decode()
ANSWERS = {"/session": [], "/session/status": {}, "/permission": [], "/question": [],
           "/autonomy/mode": {"on": True, "externalChange": [], "bypass": True}}

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if self.headers.get("Authorization") != want:
            code, body = 401, {"error": "unauthorized"}
        elif path in ANSWERS:
            code, body = 200, ANSWERS[path]
        else:
            code, body = 404, {"error": "not found"}
        data = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass

ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
