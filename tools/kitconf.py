"""Shared settings for the Swarm worker kit tools. Read only; never prints the server password.

Where the kit home is (the folder that holds swarm-bridge/, swarm-job/, briefs/, evidence/ ...):
  1. the parent of this file's folder, when that folder is called swarm-bridge (an installed kit);
  2. otherwise $SWARM_WORKER_HOME;
  3. otherwise ~/SwarmWorker.

Settings come from <home>/kit.config.json (see kit.config.example.json in the repository). Every key is optional.
Environment overrides, used by tests and by a second install: SWARM_SERVER_PORT, SWARM_MONITOR_PORT,
SWARM_TESTDB_PORT.

    python3 -I kitconf.py get server.port      # print one value (for the shell scripts)
    python3 -I kitconf.py home                 # print the kit home
    python3 -I kitconf.py template             # print brief_template.md with the configured values filled in
"""
import glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULTS = {
    "server": {"host": "127.0.0.1", "port": 47610, "user": "opencode"},
    "monitor": {"port": 47611},
    # tier -> the provider/model id Swarm knows (`swarm models`). Edit these in kit.config.json.
    "models": {"thinker": "", "worker": "", "worker-fast": ""},
    "profiles": {"build": "Swarm Build", "swarm-coder": "Swarm Coder"},
    # Swarm's per-session gate record (autonomy/<session>.jsonl). Empty: looked for in the usual places.
    "gate_dir": "",
    # extra folders the path watch records (names, sizes, times; never contents)
    "watch_extra": [],
    "hang_minutes": 15,
    # the throwaway test database (testdb.sh): its own container, 127.0.0.1 only, data in memory
    "testdb": {"port": 5435, "image": "pgvector/pgvector:pg17"},
    # judge_draft.py / judge_coder.py: the command profile (built in: rust; more in "profiles", see judge_common.py)
    # and extra file patterns never copied into a judge copy (config files that hold secrets)
    "judge": {"profile": "rust", "ignore": [], "profiles": {}},
}

# Placeholders in brief_template.md that come from the settings, not from the brief writer.
FILLED = {"<<TESTDB_PORT>>": lambda cfg: str(int(cfg["testdb"]["port"]))}


def home():
    if os.path.basename(HERE) == "swarm-bridge":
        return os.path.dirname(HERE)
    env = os.environ.get("SWARM_WORKER_HOME")
    return os.path.abspath(os.path.expanduser(env)) if env else os.path.expanduser("~/SwarmWorker")


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    path = os.path.join(home(), "kit.config.json")
    try:
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
    except FileNotFoundError:
        user = {}
    for k, v in user.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update({kk: vv for kk, vv in v.items() if not kk.startswith("_")})
        else:
            cfg[k] = v
    if os.environ.get("SWARM_SERVER_PORT"):
        cfg["server"]["port"] = int(os.environ["SWARM_SERVER_PORT"])
    if os.environ.get("SWARM_MONITOR_PORT"):
        cfg["monitor"]["port"] = int(os.environ["SWARM_MONITOR_PORT"])
    if os.environ.get("SWARM_TESTDB_PORT"):
        cfg["testdb"]["port"] = int(os.environ["SWARM_TESTDB_PORT"])
    return cfg


def fill(text, cfg=None):
    """The template text with the settings placeholders (FILLED) replaced; the brief writer's ones stay."""
    cfg = cfg or load()
    for k, f in FILLED.items():
        text = text.replace(k, f(cfg))
    return text


def server_url(cfg=None):
    s = (cfg or load())["server"]
    return "http://%s:%d" % (s["host"], int(s["port"]))


def model_id(name, cfg=None):
    """A tier (thinker / worker / worker-fast) or a full id that is one of the configured ones. None if unknown."""
    models = {k: v for k, v in (cfg or load())["models"].items() if v}
    if name in models:
        return models[name]
    return name if name in models.values() else None


def gate_dir(cfg=None):
    d = (cfg or load()).get("gate_dir") or ""
    if d:
        return os.path.expanduser(d)
    for pattern in ("~/Library/Application Support/*/swarm/autonomy", "~/.local/share/swarm/autonomy",
                    "~/.config/swarm/autonomy"):
        found = sorted(glob.glob(os.path.expanduser(pattern)))
        if found:
            return found[0]
    return ""


def basic_auth(cfg=None):
    import base64
    cfg = cfg or load()
    with open(os.path.join(HERE, ".password")) as f:
        return "Basic " + base64.b64encode(("%s:%s" % (cfg["server"]["user"], f.read().strip())).encode()).decode()


if __name__ == "__main__":
    if sys.argv[1:2] == ["home"]:
        print(home())
    elif sys.argv[1:2] == ["template"]:
        with open(os.path.join(HERE, "brief_template.md"), encoding="utf-8", newline="") as f:
            sys.stdout.write(fill(f.read()))
    elif sys.argv[1:2] == ["get"] and len(sys.argv) == 3:
        v = load()
        for part in sys.argv[2].split("."):
            v = v[part]
        print(v if not isinstance(v, (dict, list)) else json.dumps(v))
    else:
        print(__doc__)
        sys.exit(2)
