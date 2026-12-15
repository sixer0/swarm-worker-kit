#!/usr/bin/env python3
"""Pre-dispatch brief review: the mechanical half of the controller's brief gate.

    python3 -I controller/brief_review.py BRIEF.md [BRIEF.md ...]      # exit 1 when any FAIL

Reads each brief the way the worker will and checks what has cost real rounds (docs/prompt_engineering.md).
FAIL means do not dispatch, WARN means decide and note why. It never replaces reading the brief once yourself,
and it does not replace dispatch.py --dry-run, which checks the form against the template.
Kit home (only to look at INPUTS files): $SWARM_WORKER_HOME or ~/SwarmWorker. Read only.
Job kind comes from the id: a word "check" or "draft" in it, otherwise code (a "-review<k>" suffix is a code round).
"""
import os, re, sys

HOME = os.environ.get("SWARM_WORKER_HOME", os.path.expanduser("~/SwarmWorker"))
SECTIONS = ["GOAL", "INPUTS", "ALLOWED PATHS", "FORBIDDEN", "SKILLS TO LOAD", "STEPS", "DONE MEANS", "REPORT"]
LABELS = ["STATUS:", "FILES CHANGED:", "CHECKS RUN:", "QUESTIONS:", "UNSURE:"]
SECRETISH = re.compile(r"(://[^/\s:@]+:[^/\s@]+@|api[_-]?key\s*[=:]|password\s*[=:]|secret\s*[=:]|BEGIN [A-Z ]*PRIVATE KEY|\b[A-Fa-f0-9]{40,}\b)", re.I)
MAX_STEPS, MAX_ALLOWED = 9, 8


def sections(text):
    out, cur, order = {}, None, []
    for line in text.splitlines():
        m = re.match(r"## (.+?)\s*$", line)
        if m:
            cur = m.group(1)
            out[cur] = []
            order.append(cur)
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}, order


def kind_of(jid):
    if re.search(r"(^|-)check(-|$)", jid):
        return "check"
    if re.search(r"(^|-)draft(-|$)", jid):
        return "draft"
    return "code"


def review(path):
    res = []  # (level, message)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    first = text.splitlines()[0] if text else ""
    m = re.match(r"JOB: (\S+)", first)
    if not m:
        return [("FAIL", "first line is not 'JOB: <id>'")]
    jid = m.group(1)
    sec, order = sections(text)
    if order != SECTIONS:
        res.append(("FAIL", "sections are %s, expected %s in this order" % (order, SECTIONS)))
    kind = kind_of(jid)
    allowed = sec.get("ALLOWED PATHS", "")

    # 1. one job id throughout: a re-staged brief that still names the old id sends the worker to a folder that does not exist
    named = set(re.findall(r"jobs/([a-z0-9][a-z0-9-]*)/", text)) - {jid}
    in_allowed = {i for i in named if ("jobs/%s/" % i) in allowed}
    outside_inputs = {i for i in named if ("jobs/%s/" % i) in text.replace(sec.get("INPUTS", ""), "")}
    if in_allowed:
        res.append(("FAIL", "ALLOWED PATHS names another job's folder: %s (a stale id after a re-stage?)" % sorted(in_allowed)))
    elif outside_inputs:
        res.append(("WARN", "another job id appears outside INPUTS: %s (stale after a re-stage?)" % sorted(outside_inputs)))

    # 2. the stage rule: deep thinking, quality skill, THINKING.md writable
    skills = sec.get("SKILLS TO LOAD", "")
    if "worker-deep-thinking" not in skills:
        res.append(("FAIL", "SKILLS TO LOAD lacks worker-deep-thinking"))
    if "worker-quality" not in skills:
        res.append(("WARN", "SKILLS TO LOAD lacks worker-quality"))
    if kind in ("code", "draft") and "worker-coding" not in skills and "-build-" not in jid:
        res.append(("WARN", "code or draft brief without worker-coding"))
    if "worker-refusals" not in skills:
        res.append(("WARN", "no worker-refusals"))
    if ("jobs/%s/THINKING.md" % jid) not in allowed:
        res.append(("FAIL", "ALLOWED PATHS lacks THINKING.md of this job"))
    if "Plan" not in sec.get("STEPS", "")[:900]:
        res.append(("WARN", "first STEPS line does not set up the Plan-before-edit stage"))

    # 3. a file named SKILL.md is never writable by Swarm: the write is refused and the job ends BLOCKED
    for line in allowed.splitlines():
        if line.strip("- ").rstrip().endswith("SKILL.md"):
            res.append(("FAIL", "ALLOWED PATHS names a SKILL.md (%s): Swarm cannot write skills; use another file name and install it yourself" % line.strip()))

    # 4. DONE MEANS must be checkable: a count, a file, a command or a named test
    for line in sec.get("DONE MEANS", "").splitlines():
        if line.startswith("- ") and not re.search(r"\d|`|\.md|\.ts|\.py|\.rs|passes|exactly|no file", line):
            res.append(("WARN", "DONE MEANS line not checkable: %s" % line[:90]))

    # 5. REPORT labels in the template order (a FORM FAULT costs a round)
    rep = sec.get("REPORT", "")
    pos = [rep.rfind(l) for l in LABELS]
    if -1 in pos or pos != sorted(pos):
        res.append(("FAIL", "REPORT labels missing or out of order"))

    # 6. masked-secret trap: a write that would hold Swarm's masked placeholder for a secret is refused
    flagged = []
    for inp in re.findall(r"^- (jobs/\S+)", sec.get("INPUTS", ""), re.M):
        p = os.path.join(HOME, "swarm-job", inp)
        if os.path.isfile(p) and re.search(r"\.(ts|tsx|md|json|py|rs|go|txt|toml|yml|yaml)$", p):
            try:
                with open(p, errors="ignore") as f:
                    body = f.read(400000)
            except OSError:
                continue
            if SECRETISH.search(body):
                flagged.append(inp)
    # the rule must say "never copy" or "cite only by path:line"; the bare word "masked" in another rule is not enough
    have_rule = bool(
        re.search(r"(never copy|do not copy|cite (it|them|such)[^.]*only by)[^.]*(masked|\[hidden|password)", text, re.I)
        or re.search(r"(masked|\[hidden)[^.]*path:line|path:line[^.]*(masked|\[hidden)", text, re.I)
    )
    if flagged and not have_rule:
        res.append(("FAIL", "%d input file(s) hold secret-looking text (Swarm shows it masked and refuses a write that would copy it) "
                    "but the brief has no cite-by-path:line rule (trap sentence T1); first: %s" % (len(flagged), flagged[0])))
    elif flagged:
        res.append(("OK", "masked-secret rule present (%d input file(s) with secret-looking text)" % len(flagged)))

    # 7. check briefs
    if kind == "check":
        for need, why in [("VERDICT", "one verdict line"), ("F-", "numbered findings"), ("path:line", "evidence as path:line"),
                          ("You did not write", "independence statement")]:
            if need not in text:
                res.append(("WARN", "check brief lacks %s ('%s')" % (why, need)))

    # 8. size: long jobs are split jobs
    nsteps = len(re.findall(r"^\d+\. ", sec.get("STEPS", ""), re.M))
    if nsteps > MAX_STEPS:
        res.append(("WARN", "%d STEPS lines: split the job" % nsteps))
    nallowed = len([l for l in allowed.splitlines() if l.startswith("- ") and not l.endswith("THINKING.md")])
    if nallowed > MAX_ALLOWED:
        res.append(("WARN", "%d ALLOWED files besides THINKING.md: size risk, consider splitting" % nallowed))
    if not res:
        res.append(("OK", "no finding"))
    return [("INFO", "%s [%s] steps=%d allowed=%d" % (jid, kind, nsteps, nallowed))] + res


if __name__ == "__main__":
    bad = 0
    for p in sys.argv[1:]:
        print("==", p)
        for lvl, msg in review(p):
            print("  %-5s %s" % (lvl, msg))
            bad += lvl == "FAIL"
    sys.exit(1 if bad else 0)
