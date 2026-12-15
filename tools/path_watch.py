#!/usr/bin/python3
"""Path watch: records path, kind, size and mtime_ns of a few places, never contents.

  python3 -I path_watch.py snap OUT.json
  python3 -I path_watch.py diff A.json B.json [--ignore ABS_PATH ...] [--claims FILE]
diff exits 0 = no difference (or only labelled ones), 1 = differences, 2 = input error.
Labelled lines are listed but never counted: IGNORED (an --ignore path), CLAIMED (under a root listed in the claims
file, one absolute path per line: the controller's own work, guarded by git instead), NOISE (known controller and
system paths: ~/.claude.json, ~/.codex, ~/.cargo, .DS_Store, <kit home>/{missions,logs,gates,queues,briefs}).
A sample only: it proves nothing about places it does not list.
"""
import argparse, json, os, stat, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf

WS = kitconf.home()
HOME = os.path.expanduser("~")
SKIP_ANYWHERE = {".git", "node_modules"}
UNREADABLE = ["unreadable", 0, 0]
# exclude = names directly under the root; skip_out = leave out the folder of OUT.json
DEFAULT_ROOTS = [
    {"path": WS, "recursive": True, "exclude": ["swarm-job"], "skip_out": True},
    {"path": HOME + "/.config/swarm", "recursive": True},
    {"path": HOME + "/.agents", "recursive": True},
    {"path": HOME, "recursive": False, "exclude": [".local", "Desktop", "Documents", "Downloads"]},
] + [{"path": os.path.expanduser(p), "recursive": True} for p in kitconf.load().get("watch_extra", [])]


def record(st):
    kind = "link" if stat.S_ISLNK(st.st_mode) else "dir" if stat.S_ISDIR(st.st_mode) else "file"
    return [kind, st.st_size, st.st_mtime_ns]


def walk(root, out_dir, entries):
    """Add everything under one root to entries; return the state of the root."""
    path, recursive = root["path"], root["recursive"]
    exclude = set(root["exclude"])
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unreadable"
    if not stat.S_ISDIR(st.st_mode):
        entries[path] = record(st)
        return "symlink" if stat.S_ISLNK(st.st_mode) else "not a folder"
    if recursive:  # a non-recursive root lists its entries, not itself
        entries[path] = record(st)
    state, todo = "ok", [path]
    while todo:
        here = todo.pop()
        try:
            names = os.listdir(here)
        except OSError:
            if here == path:
                state = "unreadable"
            else:
                entries[here] = UNREADABLE
            continue
        for name in names:
            full = os.path.join(here, name)
            try:
                st = os.lstat(full)
            except FileNotFoundError:
                continue  # vanished while we were looking
            except OSError:
                entries[full] = UNREADABLE
                continue
            isdir = stat.S_ISDIR(st.st_mode)
            if isdir and (name in SKIP_ANYWHERE or (here == path and name in exclude)
                          or (root["skip_out"] and os.path.samestat(st, out_dir))):
                continue
            entries[full] = record(st)
            if isdir and recursive:
                todo.append(full)
    return state


def real(path):  # resolves the parent only: a root that is itself a link stays a link
    head, tail = os.path.split(os.path.abspath(path))
    return os.path.join(os.path.realpath(head), tail)


def snap(out, roots_file):
    roots = DEFAULT_ROOTS
    if roots_file:
        with open(roots_file, encoding="utf-8") as f:
            roots = json.load(f)
    roots = [{"path": real(r["path"]), "recursive": bool(r["recursive"]),
              "exclude": sorted(r.get("exclude", [])), "skip_out": bool(r.get("skip_out"))} for r in roots]
    folder = os.path.realpath(os.path.dirname(os.path.abspath(out)))
    if any(r["skip_out"] and os.path.realpath(r["path"]) == folder for r in roots):
        raise ValueError("OUT's folder is the whole watched root; put OUT in a subfolder")
    out_dir, entries = os.stat(folder), {}
    for r in roots:
        r["state"] = walk(r, out_dir, entries)
    # "x": a snapshot never overwrites another one
    with open(out, "x", encoding="utf-8") as f:
        json.dump({"out_folder": folder, "roots": roots, "entries": entries}, f)
    for r in roots:
        print("ROOT %s %s" % (r["state"], json.dumps(r["path"])))
    print("ENTRIES %d (not watched: %s)" % (len(entries), json.dumps(folder)))
    return 0


def load(path):
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    setup = [d["out_folder"]] + [{k: v for k, v in r.items() if k != "state"} for r in d["roots"]]
    return setup, {r["path"]: r["state"] for r in d["roots"]}, d["entries"]


# NOISE: paths that the controller, Claude Code, Codex, cargo and Finder write while jobs run (in one analysis,
# three of four CHECK runs had nothing else). Listed in the diff, never counted. ~/.claude.json stays readable for the
# controller through the size and mtime line dispatch.py writes into run.json.
NOISE_HOME = [".claude.json", ".codex", ".cargo"]           # under the home folder (.claude.json: also its temp files)
NOISE_WS = ["missions", "logs", "gates", "queues", "briefs"]  # under the kit home
NOISE_NAMES = {".DS_Store"}                                   # anywhere
NOISE_DIRS = {"graft", ".graft"}                              # a graft context-graph cache folder, in any repo root


def noise_rule(home, ws):
    home, ws = real(home), real(ws)
    prefixes = [(home + "/" + n).split("/") for n in NOISE_HOME] + [(ws + "/" + n).split("/") for n in NOISE_WS]
    swarm_cfg = (home + "/.config/swarm").split("/")  # Swarm's own config is never graft noise

    def is_noise(path):
        p = path.split("/")
        return (p[-1] in NOISE_NAMES or (p[:len(swarm_cfg)] != swarm_cfg and bool(NOISE_DIRS & set(p)))
                or os.path.dirname(path) == home and p[-1].startswith(".claude.json.")
                or any(p[:len(c)] == c for c in prefixes))
    return is_noise


def read_claims(claims_file, roots, home, ws):
    """CLAIMED roots: one absolute path per line in pipeline/<name>/claims.txt (the controller's integration worktree).
    A line that would hide a whole watched root, or Swarm's own config, skills or the worker home, is not applied."""
    if not claims_file:
        return []
    try:
        with open(claims_file, encoding="utf-8") as f:
            lines = [l.strip() for l in f]
    except OSError as e:
        print("NOTE claims file not read (%s): %s" % (type(e).__name__, json.dumps(claims_file)))
        return []
    home = real(home)
    guarded = [real(home + "/.config/swarm"), real(home + "/.agents"), real(ws)]
    claimed = []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        path = real(line) if os.path.isabs(line) else None
        parts = path.split("/") if path else None
        if (not path or path in ("/", home) or any(r.split("/")[:len(parts)] == parts for r in roots)
                or any(parts[:len(g.split("/"))] == g.split("/") for g in guarded)):
            print("NOTE claims line not applied (relative, a watched root or above it, or Swarm's own place): %s"
                  % json.dumps(line[:200]))
            continue
        claimed.append(parts)
    return claimed


def diff(a, b, ignore, claims_file=None, home=HOME, ws=WS):
    (set_a, st_a, a), (set_b, st_b, b) = load(a), load(b)
    if set_a != set_b:
        raise ValueError("snapshots were taken with different roots or OUT folders")
    if not all(os.path.isabs(i) for i in ignore):
        raise ValueError("--ignore needs an absolute path")
    ignored = [real(i).split("/") for i in ignore]
    claimed = read_claims(claims_file, [r["path"] for r in set_a[1:]], home, ws)
    is_noise = noise_rule(home, ws)

    def under(p, roots):
        return any(p[:len(c)] == c for c in roots)

    def label(path, old, new):
        p = path.split("/")
        if under(p, ignored):
            return "IGNORED"
        if under(p, claimed):
            return "CLAIMED"
        if is_noise(path):
            return "NOISE"
        # writing a file under an ignored or claimed root also moves the mtime of the folder that holds that root
        if bool(old and new) and old[0] == new[0] == "dir":
            if any(c[:-1] == p for c in ignored):
                return "IGNORED"
            if any(c[:-1] == p for c in claimed):
                return "CLAIMED"
        return ""

    found = 0
    for path, state in sorted(st_a.items()):
        if state != st_b[path]:  # losing a root can not be ignored
            found += 1
            print("CHANGED root %s: %s -> %s" % (json.dumps(path), state, st_b[path]))
        elif state != "ok":
            print("NOTE root %s in both snapshots: %s" % (state, json.dumps(path)))
    changed = {p: (a.get(p), b.get(p)) for p in set(a) | set(b) if a.get(p) != b.get(p)}
    labels = {p: label(p, old, new) for p, (old, new) in changed.items()}
    # A folder that only changed because a labelled entry in it was added, changed or removed (a new .DS_Store moves
    # its folder's mtime) takes that entry's label. Deepest folders first, so the label climbs one level at a time.
    children = {}
    for c in changed:
        children.setdefault(os.path.dirname(c), []).append(c)
    for p in sorted(changed, key=lambda x: -x.count("/")):
        old, new = changed[p]
        if labels[p] or not (old and new and old[0] == new[0] == "dir"):
            continue
        kids = [labels[c] for c in children.get(p, [])]
        if kids and all(kids):
            labels[p] = kids[0]
    for path in sorted(changed):
        old, new = changed[path]
        what = "ADDED" if old is None else "REMOVED" if new is None else "CHANGED"
        if labels[path]:
            what = labels[path] + " " + what
        else:
            found += 1
        # json.dumps: a newline or escape code in a name cannot fake a report line
        print("%s %s %s" % (what, (new or old)[0], json.dumps(path)))
    print("DIFFERENCES %d" % found)
    return 1 if found else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snap")
    s.add_argument("out")
    s.add_argument("--roots", help=argparse.SUPPRESS)
    d = sub.add_parser("diff")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--ignore", action="append", default=[])
    d.add_argument("--claims", help="file with one absolute path per line: changes under them are CLAIMED")
    args = ap.parse_args()
    try:
        return snap(args.out, args.roots) if args.cmd == "snap" else diff(args.a, args.b, args.ignore, args.claims)
    except Exception as e:  # never let a crash look like "1 = differences"
        print("ERROR %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
