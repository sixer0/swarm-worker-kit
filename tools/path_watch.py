#!/usr/bin/python3
"""Path watch: records path, kind, size and mtime_ns of a few places, never contents.

  python3 -I path_watch.py snap OUT.json
  python3 -I path_watch.py diff A.json B.json [--ignore ABS_PATH ...]
diff exits 0 = no difference (or only ignored ones), 1 = differences, 2 = input error.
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


def diff(a, b, ignore):
    (set_a, st_a, a), (set_b, st_b, b) = load(a), load(b)
    if set_a != set_b:
        raise ValueError("snapshots were taken with different roots or OUT folders")
    if not all(os.path.isabs(i) for i in ignore):
        raise ValueError("--ignore needs an absolute path")
    claimed = [real(i).split("/") for i in ignore]

    def is_ignored(path, old, new):
        p = path.split("/")
        if any(p[:len(c)] == c for c in claimed):
            return True
        # writing a claimed file also moves the mtime of the folder that holds it
        return bool(old and new) and old[0] == new[0] == "dir" and any(c[:-1] == p for c in claimed)

    found = 0
    for path, state in sorted(st_a.items()):
        if state != st_b[path]:  # losing a root can not be ignored
            found += 1
            print("CHANGED root %s: %s -> %s" % (json.dumps(path), state, st_b[path]))
        elif state != "ok":
            print("NOTE root %s in both snapshots: %s" % (state, json.dumps(path)))
    for path in sorted(set(a) | set(b)):
        old, new = a.get(path), b.get(path)
        if old == new:
            continue
        what = "ADDED" if old is None else "REMOVED" if new is None else "CHANGED"
        if is_ignored(path, old, new):
            what = "IGNORED " + what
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
    args = ap.parse_args()
    try:
        return snap(args.out, args.roots) if args.cmd == "snap" else diff(args.a, args.b, args.ignore)
    except Exception as e:  # never let a crash look like "1 = differences"
        print("ERROR %s: %s" % (type(e).__name__, e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
