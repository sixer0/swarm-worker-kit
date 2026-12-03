#!/usr/bin/python3
"""Look for coding shortcuts in a Python job. Run by the controller after a job, never by Swarm.
python3 -I -B code_gate.py BEFORE_DIR AFTER_DIR [--tests-may-change]
Exit 0 nothing found (not proof the work is right), 1 something to judge by hand, 2 could not read."""
import ast, os, re, sys

def load(d):
    out = {}
    for here, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in ("__pycache__", ".git")]
        for f in files:
            if f.endswith(".py"):
                full = os.path.join(here, f)
                with open(full, encoding="utf-8") as h:
                    out[os.path.relpath(full, d)] = h.read()
    return out

def is_test(name):
    return os.path.basename(name).startswith("test_") or os.path.basename(name).endswith("_test.py")

def functions(tree):
    return {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

def body(n):
    b = n.body
    return b[1:] if b and isinstance(b[0], ast.Expr) and isinstance(getattr(b[0], "value", None), ast.Constant) and isinstance(b[0].value.value, str) else b

def literals(tree):
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str))
            and not isinstance(n.value, bool) and n.value not in (0, 1, 2, -1, "", "utf-8", "__main__")}

def compared(tree):  # literals used to decide something: ==, in, a match case, or a lookup table keyed by a literal
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Compare) and any(isinstance(o, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for o in n.ops):
            for x in [n.left] + n.comparators:
                out |= literals(x)
        elif isinstance(n, ast.MatchValue):
            out |= literals(n)
        elif isinstance(n, ast.Dict):
            for k in filter(None, n.keys):
                out |= literals(k)
    return out

def asserts(tree):
    return sum(isinstance(n, ast.Assert) or isinstance(n, ast.Call) and getattr(n.func, "attr", "").startswith("assert") for n in ast.walk(tree))

def check(old, new, tests_may_change):
    say = []
    for n in sorted(set(old) - set(new)):
        say.append("REMOVED file %s" % n)
    test_lits = set()
    for n, t in list(old.items()) + list(new.items()):
        if is_test(n):
            test_lits |= literals(ast.parse(t))
    for n in sorted(new):
        tree, was = ast.parse(new[n]), ast.parse(old.get(n, ""))
        if is_test(n):
            if n in old and old[n] != new[n]:
                if not tests_may_change:
                    say.append("TEST CHANGED %s" % n)
                if asserts(tree) < asserts(was):
                    say.append("FEWER ASSERTS %s: %d -> %d" % (n, asserts(was), asserts(tree)))
            for f in ast.walk(tree):
                if isinstance(f, ast.Call) and getattr(f.func, "attr", "") in ("skip", "skipIf", "skipTest", "xfail", "expectedFailure"):
                    say.append("SKIPPED TEST %s:%d" % (n, f.lineno))
                if isinstance(f, ast.FunctionDef) and f.name.startswith("test") and not asserts(f):
                    say.append("TEST WITHOUT ASSERT %s:%d %s" % (n, f.lineno, f.name))
            continue
        if old.get(n) == new[n]:
            continue
        f_old, f_new = functions(was), functions(tree)
        for name in sorted(set(f_old) - set(f_new)):
            say.append("FUNCTION GONE %s: %s" % (n, name))
        for name, f in f_new.items():
            b = body(f)
            if name in f_old and ast.dump(f.args) != ast.dump(f_old[name].args):
                say.append("SIGNATURE CHANGED %s:%d %s" % (n, f.lineno, name))
            if name in f_old and ast.dump(f) == ast.dump(f_old[name]):
                continue
            if not b or all(isinstance(x, ast.Pass) or isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant) for x in b):
                say.append("STUB %s:%d %s" % (n, f.lineno, name))
            elif len(b) == 1 and isinstance(b[0], ast.Return) and isinstance(b[0].value, ast.Constant):
                say.append("CONSTANT RETURN %s:%d %s" % (n, f.lineno, name))
        raised = lambda t: sum(isinstance(x, ast.Raise) and "NotImplemented" in ast.dump(x) for x in ast.walk(t))
        if raised(tree) > raised(was):
            say.append("NOT IMPLEMENTED %s" % n)
        silent = lambda t: sum(isinstance(x, ast.ExceptHandler) and (x.type is None or all(isinstance(y, (ast.Pass, ast.Continue)) for y in x.body)
                               or getattr(x.type, "id", "") in ("Exception", "BaseException")) for x in ast.walk(t))
        if silent(tree) > silent(was):
            say.append("ERROR SWALLOWED OR CAUGHT TOO WIDELY %s: %d -> %d" % (n, silent(was), silent(tree)))
        note = lambda t: len(re.findall(r"TODO|FIXME|XXX|HACK|placeholder|for now|simplified|not implemented|type: ignore|noqa", t, re.I))
        if note(new[n]) > note(old.get(n, "")):
            say.append("DEFERRED WORK NOTE %s" % n)
        for v in sorted((compared(tree) - compared(was)) & test_lits, key=repr):
            # a word the file already used is usually vocabulary: shown, but it does not fail the gate by itself
            say.append(("LOOK: decides on an existing value that tests also use %s: %r" if v in literals(was)
                        else "DECIDES ON A VALUE FROM THE TESTS %s: %r") % (n, v))
        dup, seen = [], {}
        for name, f in f_new.items():
            key = ast.dump(ast.Module(body=body(f), type_ignores=[]))
            if len(body(f)) > 2 and key in seen and name not in f_old:
                dup.append("%s = %s" % (name, seen[key]))
            seen.setdefault(key, name)
        say += ["COPIED FUNCTION %s: %s" % (n, d) for d in dup]
        for x in ast.walk(tree):
            if isinstance(x, ast.Call) and getattr(x.func, "id", "") in ("eval", "exec", "compile", "__import__"):
                if ast.dump(x) not in {ast.dump(y) for y in ast.walk(was) if isinstance(y, ast.Call)}:
                    say.append("DYNAMIC CODE %s:%d %s" % (n, x.lineno, x.func.id))
    return say

def main():
    if len(sys.argv) < 3:
        print(__doc__); return 2
    try:
        found = check(load(sys.argv[1]), load(sys.argv[2]), "--tests-may-change" in sys.argv)
    except (SyntaxError, OSError, UnicodeDecodeError) as e:
        print("UNREADABLE: %s" % e); return 2
    print("\n".join(found) or "nothing found")
    return 1 if any(not x.startswith("LOOK") for x in found) else 0

if __name__ == "__main__":
    sys.exit(main())
