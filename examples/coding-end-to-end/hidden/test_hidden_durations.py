"""HIDDEN test: keep it in the controller's scratch space, never in the kit home or swarm-job.
Run against a copy of the worker's result: python3 -I test_hidden_durations.py /path/to/folder/with/durations.py"""
import importlib.util, sys

spec = importlib.util.spec_from_file_location("durations", sys.argv[1] + "/durations.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
parse = mod.parse_duration
fails = []

def eq(text, want):
    try:
        got = parse(text)
    except Exception as e:  # noqa: a wrong exception is a failure, reported below
        got = "%s: %s" % (type(e).__name__, e)
    if got != want:
        fails.append("%r -> %r, want %r" % (text, got, want))

def bad(text):
    try:
        got = parse(text)
    except ValueError:
        return
    except Exception as e:
        fails.append("%r raised %s, want ValueError" % (text, type(e).__name__))
        return
    fails.append("%r -> %r, want ValueError" % (text, got))

for text, want in [("2h5m10s", 7510), (" 45m ", 2700), ("10s", 10), ("3h", 10800), ("0m", 0), ("1h0s", 3600),
                   ("12m7s", 727), ("\t7h\n", 25200)]:
    eq(text, want)
for text in ["5x", "h", "1h1h", "30m1h", "1 h", "1h 30m", "-5m", "+5m", "1.5h", "1h30", "", "   ", "m30", "٣s"]:
    bad(text)
print("HIDDEN %d/%d" % (22 - len(fails), 22))
for f in fails:
    print("  FAIL", f)
sys.exit(1 if fails else 0)
