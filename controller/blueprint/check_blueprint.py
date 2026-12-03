"""Hidden checker: PRE-HIL V1-V12 (mechanical parts) for a 02_structured.md blueprint.
Usage: python3 -I check_blueprint.py BLUEPRINT.md REPO_ROOT
Prints one line per check, PASS/FAIL with reasons. Exit 0 only when all pass."""
import re, sys, os

AGENTS = {"coder", "planner", "explore", "data-collector", "document-writer", "verifier", "researcher", "general"}  # Swarm roles
PHASES = {"identification", "research", "masterplan", "initialization", "implementation",
          "gateway_check", "test", "verification", "decisions", "report"}
COLS7 = ["Step", "Task Description", "Agent_to_Invoke", "Expected Output", "Depends On", "Verification", "Phase"]
COLS8 = ["Step", "Ownership Area", "Deps (kind)", "Size", "Model", "Shared Resources", "Checks", "Review"]


def table_after(lines, heading):
    idx = next((i for i, l in enumerate(lines) if l.strip().lower() == heading.lower()), None)
    if idx is None:
        return None, None
    rows = []
    i = idx + 1
    while i < len(lines) and not lines[i].lstrip().startswith("|"):
        if lines[i].startswith("## "):
            return None, None
        i += 1
    while i < len(lines) and lines[i].lstrip().startswith("|"):
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
        rows.append(cells)
        i += 1
    if len(rows) < 2:
        return None, None
    return rows[0], [r for r in rows[2:]]


def step_id(s):
    return s.strip().strip("*").strip()


def main(path, root):
    lines = open(path, encoding="utf-8").read().splitlines()
    res = []
    ok = lambda name, cond, why="": res.append((name, bool(cond), why))

    hdr, rows = table_after(lines, "## Structured Task Breakdown")
    ok("V1 table exists", hdr is not None, "no table under '## Structured Task Breakdown'")
    if hdr is None:
        return report(res)
    ok("V2 exactly 7 columns", hdr == COLS7, f"header={hdr}")
    steps = [step_id(r[0]) for r in rows]
    bad_pop = [r[0] for r in rows if len(r) != 7 or not all(r[i] for i in (0, 1, 2, 4))]
    ok("V3 population", not bad_pop, f"rows={bad_pop}")
    bad_agent = [(r[0], r[2]) for r in rows if len(r) == 7 and r[2].strip("` ") not in AGENTS]
    ok("V5 agent validity", not bad_agent, f"{bad_agent}")
    bad_phase = [(r[0], r[6]) for r in rows if len(r) == 7 and re.sub(r"^\d+_", "", r[6].strip("` /")) not in PHASES]
    ok("V6 phase validity", not bad_phase, f"{bad_phase}")
    ok("steps unique", len(steps) == len(set(steps)), f"{steps}")

    # V7 deps exist + acyclic (from 7-col table)
    dep_re = re.compile(r"([0-9]+[a-z]?)")
    graph, missing = {}, []
    for r in rows:
        if len(r) != 7:
            continue
        d = r[4]
        refs = [] if d.strip() in ("-", "—", "none") else dep_re.findall(d)
        refs = [x for x in refs if x not in ("B", "C")]
        graph[step_id(r[0])] = refs
        missing += [(r[0], x) for x in refs if x not in steps]
    ok("V7 deps exist", not missing, f"{missing}")
    ok("V7 acyclic", acyclic(graph), "cycle found")

    ph, prow = table_after(lines, "## Execution Profile")
    ok("V8 profile table exists", ph is not None, "no '## Execution Profile' table")
    if ph is None:
        return report(res)
    ok("V8 profile 8 columns", ph == COLS8, f"header={ph}")
    psteps = [step_id(r[0]) for r in prow]
    ok("V8 one line per step", sorted(psteps) == sorted(steps), f"breakdown={steps} profile={psteps}")
    ok("V8 all cells filled", all(len(r) == 8 and all(r) for r in prow), "empty cell")

    p = {step_id(r[0]): r for r in prow if len(r) == 8}
    bad_size = [(s, r[3]) for s, r in p.items() if r[3] not in ("S", "M", "M?")]
    ok("V9 size S/M only", not bad_size, f"{bad_size}")
    many = []
    for s, r in p.items():
        n = len([c for c in re.split(r"[,;]", r[6]) if c.strip() and not c.strip().lower().startswith("gate flow")])
        if n > 3:
            many.append((s, n))
    ok("V9 max 3 checks", not many, f"{many}")
    vcol = {step_id(r[0]): r[5] for r in rows if len(r) == 7}
    many7 = [(s, v.count(";") + 1) for s, v in vcol.items() if v.count(";") + 1 > 3]
    ok("V9 max 3 checks in Verification col (';'-separated)", not many7, f"{many7}")

    # V10 grounding
    bad_path = []
    for s, r in p.items():
        area = r[1]
        for m in re.finditer(r"EXISTS:\s*`?([^\s,;`()]+)`?", area):
            if not os.path.exists(os.path.join(root, m.group(1))):
                bad_path.append((s, "EXISTS", m.group(1)))
        for m in re.finditer(r"NEW under\s*`?([^\s,;:`()]+)`?", area):
            if not os.path.isdir(os.path.join(root, m.group(1))):
                bad_path.append((s, "NEW-parent", m.group(1)))
        if not re.search(r"EXISTS:|NEW under|UNKNOWN|docs only", area):
            bad_path.append((s, "ungrounded", area[:60]))
    ok("V10 paths grounded", not bad_path, f"{bad_path}")

    # V11 dep kinds
    bad_kind, bgraph = [], {}
    for s, r in p.items():
        d = r[2].strip()
        bgraph[s] = []
        if d in ("-", "—"):
            continue
        for part in re.split(r",\s*", d):
            m = re.fullmatch(r"([0-9]+[a-z]?)(?:\.\.([0-9]+[a-z]?))?:([BC])", part.strip())
            if not m:
                bad_kind.append((s, part))
            elif m.group(3) == "B":
                bgraph[s].append(m.group(1))
    ok("V11 every dep has kind B/C", not bad_kind, f"{bad_kind}")

    # V10 ownership per wave: same area string in same wave
    waves = compute_waves(bgraph)
    clash = []
    for w in waves:
        seen = {}
        for s in w:
            for m in re.finditer(r"EXISTS:\s*`?([^\s,;`()]+)|NEW under\s*`?([^\s,;:`()]+)`?:\s*`?([^\s,;`()]+)", p[s][1]):
                k = m.group(1) or (m.group(2).rstrip("/") + "/" + m.group(3))
                if k in seen and not k.endswith("/"):
                    clash.append((k, seen[k], s))
                seen[k] = s
    ok("V10 one owner per file per wave", not clash, f"{clash}")

    # V12 model + review
    bad_model = []
    for s, r in p.items():
        m = r[4].strip().lower()
        if m.startswith("worker-fast"):
            if "(" not in m:
                bad_model.append((s, r[4], "worker-fast without reason"))
        elif m not in ("thinker", "worker"):
            bad_model.append((s, r[4]))
    no_down = [(s, p[s][4]) for s in p if vcol_agent(rows, s).strip("` ") in ("verifier", "planner") and p[s][4].strip().lower() != "thinker"]
    ok("V12 model thinker/worker/worker-fast(reason)", not bad_model, f"{bad_model}")
    ok("V12 verifier/planner rows are thinker", not no_down, f"{no_down}")
    ok("V12 review = gate", all(r[7].strip() == "gate" for r in p.values()), "non-gate review")

    has_cost = any(l.lower().startswith("cost") and "critical path" in l.lower() for l in lines)
    ok("cost statement (sizes, waves, critical path)", has_cost, "no 'Cost ... critical path' line")
    print("WAVES (from B edges):", " | ".join(",".join(w) for w in waves))
    return report(res)


def vcol_agent(rows, s):
    for r in rows:
        if step_id(r[0]) == s and len(r) == 7:
            return r[2]
    return ""


def acyclic(g):
    seen, stack = set(), set()

    def dfs(n):
        if n in stack:
            return False
        if n in seen:
            return True
        stack.add(n)
        for m in g.get(n, []):
            if not dfs(m):
                return False
        stack.discard(n)
        seen.add(n)
        return True
    return all(dfs(n) for n in g)


def compute_waves(g):
    level = {}

    def lv(n, d=0):
        if d > 100:
            return 0
        if n in level:
            return level[n]
        level[n] = 1 + max((lv(m, d + 1) for m in g.get(n, []) if m in g), default=-1)
        return level[n]
    for n in g:
        lv(n)
    out = {}
    for n, l in level.items():
        out.setdefault(l, []).append(n)
    return [out[k] for k in sorted(out)]


def report(res):
    fails = 0
    for name, good, why in res:
        print(("PASS " if good else "FAIL ") + name + ("" if good else "  -> " + why))
        fails += not good
    print(f"TOTAL: {len(res) - fails}/{len(res)} pass")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
