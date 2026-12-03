"""Shared parts of judge_draft.py and judge_coder.py: the judge copy, the command profile, the test database.

A profile names the commands of one language or build tool. The controller chooses it (`--profile`, default
kit.config.json "judge"."profile"); a job's own JUDGE.json never supplies commands, because that file can be the
worker's output and the controller would run whatever it says.

Built-in profile "rust" (cargo, rustfmt, clippy). Add others in kit.config.json, for example:
    "judge": {"profile": "python", "ignore": ["config.toml"],
              "profiles": {"python": {"build": null,
                                      "test": ["python3", "-m", "pytest", "-q", "tests/{test}.py"],
                                      "fmt": null, "fmt_ext": [".py"],
                                      "lint": ["python3", "-m", "pyflakes", "."],
                                      "env": {}, "warm": null, "ignore": ["__pycache__", ".venv"],
                                      "migrations": "migrations"}}}
Placeholders in a command: {package} {test} {judge} (the judge copy); an argument that is exactly {files} becomes the
worker's files whose names end in fmt_ext. A null command is skipped. "migrations": the folder in the project that
testdb.sh migrates (sqlx-cli) for each fresh database; null or missing folder: a fresh empty database.
"""
import os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitconf

BRIDGE = os.path.dirname(os.path.abspath(__file__))
HOME = kitconf.home()
TEST_TIMEOUT = 300
# Never copied into a judge copy, whatever the profile: version control and files that may hold secrets.
ALWAYS_IGNORE = [".git", ".env", ".env.*", "*.pem", "*.key", ".password"]

PROFILES = {
    "rust": {
        "build": ["cargo", "build", "--offline", "-q", "-p", "{package}", "--tests"],
        "test": ["cargo", "test", "--offline", "-q", "-p", "{package}", "--test", "{test}"],
        "fmt": ["rustfmt", "--edition", "2021", "--check", "{files}"],
        "fmt_ext": [".rs"],
        "lint": ["cargo", "clippy", "--offline", "-q", "-p", "{package}", "--all-targets", "--", "-D", "warnings"],
        "env": {"CARGO_TARGET_DIR": "{judge}/target", "CARGO_NET_OFFLINE": "true"},
        "warm": "target",
        "ignore": ["target"],
        "migrations": "migrations",
    },
}
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
JOB = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def settings():
    cfg = kitconf.load().get("judge") or {}
    return cfg if isinstance(cfg, dict) else {}


def profile(name=None):
    cfg = settings()
    name = name or cfg.get("profile") or "rust"
    profs = dict(PROFILES)
    profs.update(cfg.get("profiles") or {})
    if name not in profs or not isinstance(profs[name], dict):
        raise ValueError("unknown judge profile %r (built in: %s; add one under kit.config.json judge.profiles)"
                         % (name, ", ".join(sorted(profs))))
    p = dict(profs[name])
    for k in ("build", "test", "fmt", "lint"):
        c = p.get(k)
        if c is not None and not (isinstance(c, list) and c and all(isinstance(a, str) for a in c)):
            raise ValueError("profile %s: %s must be an argv list or null" % (name, k))
    if not p.get("test"):
        raise ValueError("profile %s has no test command" % name)
    return p


def fill(argv, vals, files=()):
    out = []
    for a in argv:
        if a == "{files}":
            out.extend(files)
            continue
        for k, v in vals.items():
            a = a.replace("{%s}" % k, v)
        out.append(a)
    return out


def sh(argv, cwd=None, env=None, timeout=None):
    try:
        r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout + r.stderr)[-6000:]
    except subprocess.TimeoutExpired:
        return 124, "timeout after %ss" % timeout
    except OSError as e:
        return 127, "could not run %s: %s" % (argv[0], e)


def out_folder(out_root, job):
    """OUT/<job>, or OUT/<job>-HHMMSS when a judge of the same job already wrote there."""
    out = os.path.join(out_root, job)
    if os.path.exists(out):
        out = "%s-%s" % (out, time.strftime("%H%M%S"))
    os.makedirs(out)
    return out


def job_folder(job):
    d = os.path.join(HOME, "swarm-job", "jobs", job)
    return d if JOB.fullmatch(job) and os.path.isdir(d) else None


def make_copy(repo, judge, prof):
    ignore = ALWAYS_IGNORE + list(prof.get("ignore") or []) + list(settings().get("ignore") or [])
    shutil.copytree(repo, judge, symlinks=True, ignore=shutil.ignore_patterns(*ignore))


def take_worker_files(evidence, job, project, jobdir, judge):
    """Copy every file the worker wrote under jobs/<job>/<project>/ (ALLOWED ADDED or CHANGED in changes.txt) onto the
    judge copy. Returns the list of paths relative to the project, or None when changes.txt is missing."""
    prefix = "jobs/%s/%s/" % (job, project.strip("/"))
    try:
        lines = open(os.path.join(evidence, "changes.txt"), encoding="utf-8").read().splitlines()
    except OSError:
        return None
    got = []
    for line in lines:
        m = re.match(r'^ALLOWED (?:ADDED|CHANGED) file "([^"]+)"', line)
        if not (m and m.group(1).startswith(prefix)):
            continue
        rel = m.group(1)[len(prefix):]
        if not rel or ".." in rel.split("/") or os.path.isabs(rel):
            continue
        os.makedirs(os.path.dirname(os.path.join(judge, rel)) or judge, exist_ok=True)
        shutil.copy(os.path.join(jobdir, project.strip("/"), rel), os.path.join(judge, rel))
        got.append(rel)
    return got


def warm(repo, judge, prof):
    w = prof.get("warm")
    if w and os.path.isdir(os.path.join(repo, w)):
        flags = ["-c", "-R"] if sys.platform == "darwin" else ["-R", "--reflink=auto"]
        sh(["cp"] + flags + [os.path.join(repo, w), os.path.join(judge, w)])


def env_for(prof, judge):
    env = dict(os.environ)
    for k in ("PGPASSWORD", "DATABASE_URL"):
        env.pop(k, None)
    vals = {"judge": judge}
    env.update({k: fill([v], vals)[0] for k, v in (prof.get("env") or {}).items()})
    return env


class TestDB:
    """Fresh databases on the throwaway test database (testdb.sh), all under one prefix, swept at the end."""

    def __init__(self, prefix, judge, prof):
        self.prefix, self.n = prefix, 0
        self.cmd = ["sh", os.path.join(BRIDGE, "testdb.sh")]
        mig = prof.get("migrations")
        self.mig = os.path.join(judge, mig) if mig and os.path.isdir(os.path.join(judge, mig)) else None

    def new(self):
        self.n += 1
        r = subprocess.run(self.cmd + ["new", "%s%d" % (self.prefix, self.n)] + ([self.mig] if self.mig else []),
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        dsn = (r.stdout.strip().splitlines() or [""])[-1]
        if r.returncode or not dsn.startswith("postgresql://"):
            return None, r.stdout + r.stderr
        return dsn, ""

    def sweep(self):
        sh(self.cmd + ["sweep", self.prefix])


def stop_strays(judge):
    """After a test timeout: stop processes still running from the judge copy (never anything else)."""
    if shutil.which("pkill"):
        sh(["pkill", "-f", judge])
