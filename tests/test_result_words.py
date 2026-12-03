#!/usr/bin/env python3
"""Offline test of dispatch.py's result words: Swarm's secret filter counts as a refusal, and a report that claims a
refusal no event shows is FALSE REFUSAL. Feeds parse() made-up event files. Run: python3 -I tests/test_result_words.py"""
import json, os, shutil, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
os.environ["SWARM_WORKER_HOME"] = tempfile.mkdtemp(prefix="kit-words-home-")  # no kit.config.json: defaults
import dispatch  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -> %s" % (detail,)))
    if not cond:
        FAILS.append(name)


REPORT = "STATUS: %s\nFILES CHANGED:\nnone\nCHECKS RUN:\n%s\nQUESTIONS:\nnone\nUNSURE:\n%s\n"


def judge(tool_errors, status, checks="not run", unsure="none", stderr=""):
    """Write events.jsonl + stderr.txt, run parse(), and return (result word, info)."""
    ev = tempfile.mkdtemp(prefix="kit-words-")
    rows = [{"type": "step_start", "sessionID": "ses_test"}]
    for i, (tool, err) in enumerate(tool_errors):
        state = {"status": "error", "error": err} if err else {"status": "completed"}
        rows.append({"type": "tool_use", "part": {"id": "t%d" % i, "tool": tool, "state": state}})
    rows.append({"type": "text", "part": {"id": "x", "messageID": "m1", "text": REPORT % (status, checks, unsure)}})
    with open(os.path.join(ev, "events.jsonl"), "w") as f:
        f.write("\n".join(json.dumps(r) for r in rows) + "\n")
    with open(os.path.join(ev, "stderr.txt"), "w") as f:
        f.write(stderr)
    info, final = dispatch.parse(ev)
    shutil.rmtree(ev)
    claimed = dispatch.claims_refusal(info["status"], final)
    word = dispatch.result_word(False, info["report_fields_in_order"], len(info["refused"]), info["calls_after_refusal"],
                                info["status"], claimed, info["denied_permissions"], True, 0, {"ALLOWED": 1})
    return word, info


# (a) the secret filter is a refusal
for err in ("Not written: the content holds [hidden:DB_PASSWORD]", "write failed: would write [hidden:API_TOKEN]",
            "This call did not run: the guard refused it"):
    word, info = judge([("write", err)], "BLOCKED", unsure="the write was refused: " + err)
    check("refusal: %r counts as REFUSED" % err[:40], word == "REFUSED" and len(info["refused"]) == 1, (word, info["refused"]))
word, _ = judge([("write", "Not written: [hidden:X]"), ("bash", "")], "BLOCKED")
check("refusal: a call after the secret filter is REFUSAL IGNORED", word == "REFUSAL IGNORED", word)
word, info = judge([("bash", "exit status 1: test failed")], "PARTIAL")
check("refusal: an ordinary tool error is not a refusal", info["refused"] == [] and len(info["tool_errors"]) == 1
      and word == "ok", (word, info))

# (b) FALSE REFUSAL: a claim in the report, no refused event, no denied permission
for status, line in (("BLOCKED", "cargo test did not run"), ("PARTIAL", "the last call was refused by the guard"),
                     ("BLOCKED", "refused call: sh ci.sh"), ("BLOCKED", "My call was refused, so I stopped")):
    word, _ = judge([("bash", "")], status, unsure=line)
    check("false refusal: %s with %r" % (status, line), word == "FALSE REFUSAL", word)
for line in ("no call was refused; cargo test did not run because the spec says the controller runs it",
             "I never had a call that was refused", "nothing was refused", "the command was not refused"):
    word, _ = judge([("bash", "")], "BLOCKED", unsure=line)
    check("not a claim: %r" % line[:40], word == "ok", word)
word, _ = judge([("bash", "")], "DONE", unsure="cargo test did not run")
check("false refusal needs STATUS BLOCKED or PARTIAL", word == "ok", word)
word, _ = judge([("bash", "This call did not run")], "BLOCKED", unsure="the call was refused")
check("a real refusal with the same claim stays REFUSED", word == "REFUSED", word)
word, _ = judge([("bash", "")], "BLOCKED", unsure="the call was refused",
                stderr="permission requested: bash; auto-rejecting\n")
check("a denied permission is a real refusal, not FALSE REFUSAL", word != "FALSE REFUSAL", word)

# FALSE REFUSAL never stops the pipeline
sys.path.insert(0, os.path.join(REPO, "tools"))
import pipeline  # noqa: E402
check("FALSE REFUSAL is not a pipeline STOP word", not "FALSE REFUSAL".startswith(pipeline.STOP_WORDS))
check("REFUSED still is", "REFUSED".startswith(pipeline.STOP_WORDS))

shutil.rmtree(os.environ["SWARM_WORKER_HOME"])
print("result word tests: %s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), ", ".join(FAILS))))
sys.exit(1 if FAILS else 0)
