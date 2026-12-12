#!/usr/bin/env python3
"""test-janitor-silent.py: the proposed watchdog rule JANITOR-SILENT, on a COPY of train/ with watchdog.py.diff applied.
Nothing in the checkout and nothing live is changed; no ssh, no systemd. The pass file it reads is written by the
janitor's own write_last(), so the two sides are tested against each other, not against a hand-written sample.
Run: python3 train/patches/janitor-silent/test-janitor-silent.py   (exit 1 on any FAIL)"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
TMP = tempfile.mkdtemp(prefix="janitor-silent-")
os.environ["TRAIN_V3_STATE"] = os.path.join(TMP, "state")
os.makedirs(os.environ["TRAIN_V3_STATE"])
LAST = os.path.join(TMP, "state", "disk-janitor.last")
TIMER = os.path.join(TMP, "train-disk-janitor.timer")
os.environ["TRAIN_JANITOR_TIMER"] = TIMER
fails = 0


def ok(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


shutil.copytree(os.path.join(REPO, "train"), os.path.join(TMP, "train"), ignore=shutil.ignore_patterns("__pycache__", "patches", "tests"))
sys.path.insert(0, os.path.join(TMP, "train", "lib"))
sys.path.insert(0, os.path.join(TMP, "train", "bin"))
import watchdog as ORIG   # noqa: E402
ok("before the patch the watchdog has no such rule (the alert does not exist today)", not hasattr(ORIG, "rule_janitor_silent"))
del sys.modules["watchdog"]
r = subprocess.run(["git", "apply", os.path.join(HERE, "watchdog.py.diff")], cwd=TMP, capture_output=True, text=True)   # TMP is no repository: a plain apply
ok("watchdog.py.diff applies to this checkout's train/bin/watchdog.py", r.returncode == 0)
import watchdog as W          # noqa: E402
import disk_janitor as J      # noqa: E402
import trainlib as T          # noqa: E402

NOW = T.now()
HOST = "worker_b"


def rule(**h):
    base = {"state": "ok", "t": NOW - 60, "ok_t": NOW - 60, "installed": True, "result": "worker_b: nothing to do"}
    base.update(h)
    return [(a.id, a.severity) for a in W.rule_janitor_silent({"now": NOW, "janitor": base})]


ok("the rule is in the table, and needs no store (it must speak while the event log is down)", ("rule_janitor_silent", "JANITOR-", False) in [(r_.__name__, p, n) for r_, p, n in W.RULES])
ok("the timer is in TIMERS with its 10-minute period (TIMER-STOPPED and TIMER-RUN-FAILED cover it)", ("train-disk-janitor.timer", 600) in [(t[0], t[3]) for t in W.TIMERS])
ok("a pass a minute ago: quiet", rule() == [])
ok("a last pass 29 minutes old: quiet", rule(t=NOW - 29 * 60, ok_t=NOW - 29 * 60) == [])
ok("a last pass 31 minutes old: JANITOR-SILENT (warn)", rule(t=NOW - 31 * 60, ok_t=NOW - 31 * 60) == [("JANITOR-SILENT", "warn")])
ok("passes still run but the last good one is 31 minutes old: JANITOR-SILENT", rule(ok_t=NOW - 31 * 60, result="worker_b: error: the inventory did not come back whole") == [("JANITOR-SILENT", "warn")])
ok("passes run and none has ever been good: JANITOR-SILENT", rule(ok_t=None) == [("JANITOR-SILENT", "warn")])
ok("the pass file unreadable: JANITOR-SILENT", rule(state="unreadable", t=None, ok_t=None) == [("JANITOR-SILENT", "warn")])
ok("no pass file and the timer installed: JANITOR-SILENT", rule(state="absent", t=None, ok_t=None) == [("JANITOR-SILENT", "warn")])
ok("no pass file and no timer installed (not deployed): quiet", rule(state="absent", t=None, ok_t=None, installed=False) == [])
ok("switched off on purpose: one info line, JANITOR-OFF, not a warning", rule(result="worker_b: off: /x/DISK-JANITOR-OFF is present") == [("JANITOR-OFF", "info")])
ok("skipped for load or a stopped host is a pass: quiet", rule(result="worker_b: skipped for load: load1 96 is at or over the ceiling 80 (3 action(s) wait)") == [])
ok("no janitor facts at all: quiet", W.rule_janitor_silent({"now": NOW}) == [])
m = W.rule_janitor_silent({"now": NOW, "janitor": {"state": "ok", "t": NOW - 3600, "ok_t": NOW - 3600, "installed": True, "result": ""}})[0].message
ok("the message says how long, what it costs and what to run", "60 min ago" in m and "systemctl --user status train-disk-janitor.timer" in m and "docs/DISK-JANITOR.md" in m)

# against the file the janitor really writes
ok("no file, no timer: absent, not installed", W.janitor_facts(LAST, TIMER) == {"state": "absent", "t": None, "ok_t": None, "installed": False, "result": ""})
open(TIMER, "w").close()
good = {"mode": "apply", "ok": True, "result": "nothing to do", "free_bytes": 1, "actions": 0, "bytes_freed": 0, "planned": 0}
w = J.write_last({HOST: good}, LAST)
f = W.janitor_facts(LAST, TIMER)
ok("the janitor's own write_last() is read: ok, t and ok_t now, the host's result", f["state"] == "ok" and f["t"] == w["t"] == f["ok_t"] and f["installed"] and f["result"] == "worker_b: nothing to do")
ok("... and the rule is quiet on it", W.rule_janitor_silent({"now": T.now(), "janitor": f}) == [])
J.write_last({HOST: dict(good, ok=False, result="error: another cleaner is running (unit l6-reclaim-loop.service)")}, LAST)
f = W.janitor_facts(LAST, TIMER)
ok("a failed pass moves t and keeps ok_t", f["ok_t"] == w["t"] and f["t"] >= w["t"])
ok("... and 31 minutes of failed passes is JANITOR-SILENT with the last pass's own words", "another cleaner is running" in W.rule_janitor_silent({"now": f["t"] + 1, "janitor": dict(f, ok_t=f["t"] - 1900)})[0].message)
J.write_last({HOST: dict(good, result="off: /x/DISK-JANITOR-OFF is present")}, LAST)
ok("a pass that found the off switch reads as JANITOR-OFF", [a.id for a in W.rule_janitor_silent({"now": T.now(), "janitor": W.janitor_facts(LAST, TIMER)})] == ["JANITOR-OFF"])
open(LAST, "w").write("{not json")
ok("a broken pass file: unreadable", W.janitor_facts(LAST, TIMER)["state"] == "unreadable")
open(LAST, "w").write(json.dumps({"t": "yesterday"}))
ok("a pass file with no time in it: unreadable", W.janitor_facts(LAST, TIMER)["state"] == "unreadable")

shutil.rmtree(TMP, ignore_errors=True)
print("FAILS", fails)
sys.exit(1 if fails else 0)
