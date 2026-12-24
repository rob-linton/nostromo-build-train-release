#!/usr/bin/env python3
"""Tests for the disk janitor (train/bin/disk_janitor.py).

Two kinds:
  - plan(): the pure decision, on inventories written out here (budget order, idle only, both targets counted, the
    restore line, never a live slot, never kept-*, never a protected or held path, leftovers first, stale families
    only listed unless allowed);
  - the HOST scripts, run locally with bash against a temp folder standing in for /home/builduser: real git clones and
    worktrees, real background processes holding a cwd, a command line and a CARGO_TARGET_DIR. Both halves are
    asserted: what must go is gone, and what is live, kept, held or protected is still there.
  - planted faults: with a liveness check taken out (of the plan, or of the host script) the same both-halves check
    must report a failure. train/tests/disk-janitor-mutants.py plants the same faults in the source and requires this
    file to exit 1.

Nothing outside the temp folders is touched: no ssh, no host, no file of the real state folder.
Run: python3 train/tests/test_disk_janitor.py [name ...]   (exit 1 on any FAIL; names pick test functions)"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="disk-janitor-test-")
os.environ["TRAIN_V3_STATE"] = os.path.join(TMP, "state")
os.environ["TRAIN_RR"] = os.path.join(TMP, "rr")
os.environ["TRAIN_STAGE89"] = os.path.join(TMP, "stage89")
for d in ("state", "rr", "stage89"):
    os.makedirs(os.path.join(TMP, d))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import disk_janitor as J   # noqa: E402
import trainlib as T       # noqa: E402

# every git command a HOST script runs is written down (principle 2: worktrees go through git, and the test can tell)
REAL_GIT = shutil.which("git")
GIT_LOG = os.path.join(TMP, "git.log")
os.makedirs(os.path.join(TMP, "shim"))
with open(os.path.join(TMP, "shim", "git"), "w") as _f:
    _f.write('#!/bin/sh\necho "$*" >> "%s"\necho "git $(nice) $(ionice -p $$ 2>/dev/null | cut -d: -f1) $*" >> "%s"\nexec "%s" "$@"\n' % (GIT_LOG, os.path.join(TMP, "prio.log"), REAL_GIT))
os.chmod(os.path.join(TMP, "shim", "git"), 0o755)
# ... and rm can be made to wait once, so a test can start a process BETWEEN two actions of one host script
PRIO_LOG = os.path.join(TMP, "prio.log")
# the IO-BRAKE: the host reads this file where /proc/pressure/io would be, and its sleep is this shim
PSI = os.path.join(TMP, "pressure-io")
PSI_LOW = "some avg10=1.50 avg60=2.00 avg300=3.00 total=1\nfull avg10=0.50 avg60=0.10 avg300=0.10 total=1\n"
PSI_HIGH = "some avg10=80.25 avg60=72.39 avg300=68.70 total=63115543868\nfull avg10=62.94 avg60=56.49 avg300=49.76 total=3\n"
SLEEP_LOG = os.path.join(TMP, "sleep.log")
SLEEP_HOOK = os.path.join(TMP, "sleep-hook")
with open(os.path.join(TMP, "shim", "sleep"), "w") as _f:
    _f.write('#!/bin/sh\necho "$*" >> "%s"\n'
             'if [ -e "%s.clear" ]; then printf "some avg10=1.00 avg60=9 avg300=9 total=1\\n" > "%s"; exit 0; fi\n'
             'if [ -e "%s.fast" ]; then exit 0; fi\nexec "%s" "$@"\n' % (SLEEP_LOG, SLEEP_HOOK, PSI, SLEEP_HOOK, shutil.which("sleep")))
os.chmod(os.path.join(TMP, "shim", "sleep"), 0o755)
REAL_RM = shutil.which("rm")
RM_HOOK = os.path.join(TMP, "rm-hook")
with open(os.path.join(TMP, "shim", "rm"), "w") as _f:
    _f.write('#!/bin/sh\necho "rm $(nice) $(ionice -p $$ 2>/dev/null | cut -d: -f1) $*" >> "%s"\n' % os.path.join(TMP, "prio.log"))
    _f.write('if [ -e "%s.armed" ] && [ ! -e "%s.done" ]; then : > "%s.want"; while [ ! -e "%s.ready" ]; do sleep 0.05; done; : > "%s.done"; fi\n'
             'exec "%s" "$@"\n' % (RM_HOOK, RM_HOOK, RM_HOOK, RM_HOOK, RM_HOOK, REAL_RM))
os.chmod(os.path.join(TMP, "shim", "rm"), 0o755)

GB = J.GB
NOW = 1_800_000_000
HOST = "worker_b"
ROOT = "/home/builduser"
SHA_A, SHA_B, SHA_C = "a" * 40, "b" * 40, "c" * 40
fails = 0
procs = []


def ok(name, cond):
    global fails
    print(("PASS " if cond else "FAIL ") + name)
    fails += 0 if cond else 1


def cfg(**kw):
    """The policy with EVERY scope on and no key prefix protected, so each rule is tested; the shipped defaults (three
    scopes, l3* protected) have their own test."""
    c = dict(J.DEFAULTS)
    c.update(protect=[], allow=[], _ignored=[], scopes="all", offload_protect="", gatearm_idle_h=24)   # the fixtures' arm worktrees are aged for 24 h
    c.update(kw)
    return c


# ---------------------------------------------------------------- written-out inventories for plan()
def target(slot, name="remote-target-l6", used=NOW - 86400, size=100 * GB, **kw):
    return dict({"dir": "review_lane-" + slot, "name": name, "path": "%s/review_lane-%s/%s" % (ROOT, slot, name),
                 "top_mtime": used, "fp_mtime": used - 5, "symlink": 0, "bytes": size, "size_note": "ok"}, **kw)


def worktree(slot, name=None, age=30000, **kw):
    name = name or "%s-%d" % (SHA_A, NOW - age)
    return dict({"dir": "review_lane-" + slot, "name": name, "path": "%s/review_lane-%s/remote-wt/%s" % (ROOT, slot, name),
                 "mtime": NOW - age, "symlink": 0, "gitdir": "%s/review_lane-%s/remote-clone/.git/worktrees/x" % (ROOT, slot),
                 "nproc": 0, "procs": [], "bytes": 2 * GB, "size_note": "ok"}, **kw)


def slot(name, targets=(), worktrees=(), **kw):
    return dict({"name": "review_lane-" + name, "path": ROOT + "/review_lane-" + name, "slot": name, "lock1": "idle",
                 "lock2": "idle", "lock_line": "", "nproc": 0, "procs": [], "symlink": 0, "newest": NOW - 100,
                 "targets": list(targets), "worktrees": list(worktrees)}, **kw)


def family(name, idle_days=30, **kw):
    return dict({"name": name, "path": ROOT + "/" + name, "slot": None, "lock1": None, "lock2": None, "lock_line": "",
                 "nproc": 0, "procs": [], "symlink": 0, "newest": NOW - idle_days * 86400, "bytes": 50 * GB, "size_note": "ok"}, **kw)


def leftover(path, **kw):
    return dict({"path": path, "mtime": NOW - 90000, "symlink": 0, "nproc": 0, "procs": [], "bytes": 150 * GB, "size_note": "ok"}, **kw)


def okey(name, idle_h=72, **kw):
    return dict({"key": name, "path": "%s/offload/%s" % (ROOT, name), "symlink": 0, "newest": NOW - idle_h * 3600, "nproc": 0, "procs": [],
                 "wt_gitdir": ROOT + "/sample_project/.git/worktrees/wt", "bytes": 6 * GB, "size_note": "ok"}, **kw)


def arm(pr, idle_h=72, name=None, **kw):
    name = name or "wt-%d-par" % pr
    return dict({"container": "gatearm", "name": name, "path": "%s/gatearm/%s" % (ROOT, name), "kind": "wt", "mtime": NOW - idle_h * 3600, "symlink": 0,
                 "gitdir": ROOT + "/sample_project/.git/worktrees/" + name, "top_mtime": 0, "fp_mtime": 0, "nproc": 0, "procs": [],
                 "bytes": GB, "size_note": "ok"}, **kw)


def inv(slots=(), families=(), reclaim=(), free=4500 * GB, total=10000 * GB, complete=True, offload=(), tmp=(), centries=(), evidence=()):
    """A 10,000 GB disk: 50% used is 5,000 GB free (cleaning starts under it), 45% used is 5,500 GB free (the restore line)."""
    fams = list(families) + [{k: v for k, v in s.items() if k not in ("targets", "worktrees")} for s in slots]
    return {"complete": complete, "host": {"root": ROOT, "free": free, "total": total, "load1": "10.0", "now": NOW, "cleaners": ""},
            "families": fams, "slots": {s["name"]: s for s in slots}, "reclaim": list(reclaim), "offload": list(offload), "tmp": list(tmp),
            "centries": list(centries), "evidence": list(evidence), "odd": [], "bad_lines": 0, "end": {"secs": 1, "measure_stopped": ""}}


def refs(**kw):
    return dict({"complete": True, "roots": [], "paths": {}, "hold": {}, "hold_files": [], "rows_ok": True,
                 "rows_note": "0 live row(s)", "rows": [], "release_sha8": [], "picks_ok": True, "picked": {}, "offload_locked": [],
                 "arms": {"ok": True, "units": {}, "unparsed": [], "markers": {}}}, **kw)


def paths(actions, action=None, act=True):
    return [a["path"] for a in actions if a["act"] == act and (action is None or a["action"] == action)]


# ---------------------------------------------------------------- plan(): the budget
def t_budget_order_and_restore_line():
    a_l6 = target("a", used=NOW - 5 * 86400, size=150 * GB)
    a_guest = target("a", "remote-target-guest", used=NOW - 4 * 86400, size=100 * GB)
    b_l6 = target("b", used=NOW - 3 * 86400, size=200 * GB)
    c_l6 = target("c", used=NOW - 2 * 86400, size=300 * GB)
    d_l6 = target("d", used=NOW - 1 * 86400, size=400 * GB)
    i = inv([slot("d", [d_l6]), slot("c", [c_l6]), slot("a", [a_guest, a_l6]), slot("b", [b_l6])], free=4900 * GB)
    p = J.plan(i, cfg(), refs())
    got = paths(p, "clean-target")
    ok("over 50% used (51%): warm targets go least recently used first", got[:3] == [a_l6["path"], a_guest["path"], b_l6["path"]])
    ok("both targets of one slot are counted (the l6 and the guest target of slot a both go)", a_l6["path"] in got and a_guest["path"] in got)
    # 4900 + 150 + 100 + 200 = 5350 < 5500, so c goes too (5650); d is past the restore line
    ok("cleaning goes on to 45% used, not just back under 50% (5,350 GB free is not enough, 5,650 is)", got == [a_l6["path"], a_guest["path"], b_l6["path"], c_l6["path"]])
    ok("the most recently used target is left warm", d_l6["path"] not in got)
    p = J.plan(inv([slot("a", [a_l6, a_guest]), slot("b", [b_l6])], free=5000 * GB), cfg(), refs())
    ok("at 50% used exactly: no warm target goes (over, not at)", paths(p, "clean-target") == [])
    p = J.plan(inv([slot("a", [a_l6, a_guest]), slot("b", [b_l6])], free=5400 * GB), cfg(), refs())
    ok("between 45% and 50% used: nothing starts (no flapping)", paths(p, "clean-target") == [])
    p = J.plan(inv([slot("a", [a_l6]), slot("b", [b_l6])], free=None), cfg(), refs())
    ok("free space unread: the budget decides nothing", paths(p, "clean-target") == [])
    p = J.plan(inv([slot("a", [a_l6]), slot("b", [b_l6])], free=4900 * GB, total=None), cfg(), refs())
    ok("the disk's size unread: the budget decides nothing", paths(p, "clean-target") == [])
    p = J.plan(inv([slot("a", [a_l6]), slot("b", [b_l6])], free=4900 * GB), cfg(start_used_pct=60, restore_used_pct=55), refs())
    ok("the lines come from the config (start at 60% used: 51% used starts nothing)", paths(p, "clean-target") == [])
    ok("the lines are shares of the size the HOST read, not fixed GB: a 7,935 GB disk starts under 3,967.5 GB free and restores to 4,364.25",
       J.budget_lines({"total": 7935 * GB}, cfg()) == (7935 * GB * 50 // 100, 7935 * GB * 55 // 100, 7935 * GB * 15 // 100))
    half = inv([slot("a", [a_l6])], free=3000 * GB, total=6200 * GB)
    ok("the same free space is over the line on one disk and under it on a smaller one", paths(J.plan(half, cfg(), refs()), "clean-target") == [a_l6["path"]]
       and paths(J.plan(inv([slot("a", [a_l6])], free=3000 * GB, total=5900 * GB), cfg(), refs()), "clean-target") == [])
    ok("the default policy is the operator's: start over 50% used, restore to 45%", (J.DEFAULTS["start_used_pct"], J.DEFAULTS["restore_used_pct"]) == (50, 45))


def t_budget_counts_everything_else_first():
    lo = leftover(ROOT + "/review_lane-a/remote-target-l6.reclaim-20261211T101500Z", bytes=450 * GB)
    wt = worktree("a", bytes=60 * GB)
    a_l6 = target("a", used=NOW - 5 * 86400, size=150 * GB)
    b_l6 = target("b", used=NOW - 3 * 86400, size=200 * GB)
    p = J.plan(inv([slot("a", [a_l6], [wt]), slot("b", [b_l6])], reclaim=[lo], free=4990 * GB), cfg(), refs())
    ok("a leftover and an orphan worktree count toward the one budget: 4,990 + 450 + 60 reaches 5,500 and no warm target goes",
       paths(p, "clean-target") == [] and len(paths(p)) == 2)
    keys = [okey("l3-a-00000001", bytes=300 * GB), okey("l3-b-00000002", bytes=210 * GB)]
    p = J.plan(inv([slot("a", [a_l6]), slot("b", [b_l6])], offload=keys, free=4990 * GB), cfg(), refs())
    ok("dead offload keys count toward it too: 4,990 + 300 + 210 reaches 5,500 and no warm target goes", paths(p, "clean-target") == [] and len(paths(p, "remove-offload")) == 2)
    p = J.plan(inv([slot("a", [a_l6], [wt]), slot("b", [b_l6])], reclaim=[dict(lo, bytes=100 * GB)], free=4990 * GB), cfg(), refs())
    ok("when they are not enough the least recently used target goes as well, and only as many as needed",
       paths(p, "clean-target") == [a_l6["path"], b_l6["path"]][:2] and [a["action"] for a in p if a["act"]][:2] == ["delete-leftover", "remove-worktree"])


def t_budget_unknown_sizes_and_small_targets():
    a = target("a", used=NOW - 5 * 86400, size=None)
    b = target("b", used=NOW - 4 * 86400, size=None)
    c = target("c", used=NOW - 3 * 86400, size=700 * GB)
    d = target("d", used=NOW - 2 * 86400, size=700 * GB)
    p = J.plan(inv([slot("a", [a]), slot("b", [b]), slot("c", [c]), slot("d", [d])], free=4900 * GB), cfg(), refs())
    ok("a target of unknown size is still taken in its turn and counted as freeing nothing (the host stops at the real restore line)",
       paths(p, "clean-target") == [a["path"], b["path"], c["path"]])
    tiny = target("e", used=NOW - 9 * 86400, size=GB // 2)
    p = J.plan(inv([slot("e", [tiny]), slot("c", [c])], free=4900 * GB), cfg(), refs())
    ok("a target under min_target_gb is not worth a cold build", paths(p, "clean-target") == [c["path"]])
    many = [slot("%d" % n, [target("%d" % n, used=NOW - (20 - n) * 3600, size=GB * 2)]) for n in range(10)]
    p = J.plan(inv(many, free=1000 * GB), cfg(max_actions=4), refs())
    ok("max_actions caps one pass; the rest are deferred, not dropped", len(paths(p)) == 4 and sum(1 for x in p if x["action"] == "deferred") == 6)
    nofp = target("f", used=0, size=300 * GB)
    nofp["fp_mtime"] = 0
    p = J.plan(inv([slot("f", [nofp]), slot("c", [c])], free=4900 * GB), cfg(), refs())
    ok("a target whose use time could not be read is treated as just used (it goes last)", paths(p, "clean-target")[0] == c["path"])


# ---------------------------------------------------------------- plan(): liveness
def live_cases():
    t = target("a", used=NOW - 9 * 86400)
    w = worktree("a")
    row = {"tag": "cover15000-aaaaaaaa-a", "slot": "a", "sha8": "dddddddd", "state": "queued"}
    return t, w, (
        ("HOLDER on the first lock read", dict(lock1="busy", lock_line="HOLDER {}"), refs()),
        ("WAITING on the second lock read only", dict(lock2="busy", lock_line="WAITING {}"), refs()),
        ("a process naming the slot folder", dict(nproc=1, procs=[[4242, "cwd", ROOT + "/review_lane-a/remote-wt/x"]]), refs()),
        ("a process count that was not read", dict(nproc=None), refs()),
        ("a queued row in the store on this slot", {}, refs(rows=[row])),
        ("a running row in the store on this slot", {}, refs(rows=[dict(row, state="running")])),
        ("the store's row list not usable", {}, refs(rows_ok=False, rows_note="stale")),
        ("a pick of this slot by the launcher 60 s ago (the row is on its way)", {}, refs(picked={"a": 60})),
        ("the picker's ledger not readable", {}, refs(picks_ok=False)),
        ("no lock file", dict(lock1="missing", lock2="missing"), refs()),
        ("an unreadable lock file", dict(lock1="unreadable", lock2="unreadable"), refs()),
    )


def t_never_a_live_slot():
    t, w, cases = live_cases()
    base = J.plan(inv([slot("a", [t], [w])]), cfg(), refs())
    ok("the idle slot (control): its target and its orphan worktree both go", t["path"] in paths(base) and w["path"] in paths(base))
    for name, sl, r in cases:
        p = J.plan(inv([slot("a", [t], [w], **sl)]), cfg(), r)
        ok("never a live slot: " + name + " -> its target stays", t["path"] not in paths(p))
        ok("never a live slot: " + name + " -> its worktree stays", w["path"] not in paths(p))
    other = {"tag": "cover15000-aaaaaaaa-b", "slot": "b", "sha8": "dddddddd", "state": "running"}
    p = J.plan(inv([slot("a", [t], [w])]), cfg(), refs(rows=[other]))
    ok("a row on ANOTHER slot does not hold this one", t["path"] in paths(p))
    p = J.plan(inv([slot("a", [t], [w])]), cfg(), refs(picked={"b": 5}))
    ok("a pick of ANOTHER slot does not hold this one", t["path"] in paths(p))
    p = J.plan(inv([slot("a", [t])], complete=False), cfg(), refs())
    ok("an inventory that did not arrive whole decides nothing", p == [])
    led = os.path.join(T.RR, "slotpick-recent.txt")
    now = T.now()
    open(led, "w").write("# %d HOLD: PACE: worker_b(...)\n2b %d\n9 %d\n9 %d\no %d\nzzz 5\n\n" % (now, now - 30, now - 900, now - 100, now - 601))
    ok("the picker's ledger: slots picked in the last 600 s, each with its newest pick; older picks and note lines are not picks",
       J.read_recent_picks(cfg()) == (True, {"2b": 30, "9": 100}))
    os.remove(led)
    ok("no ledger: not readable, and then no slot is called idle", J.read_recent_picks(cfg()) == (False, {}))


def t_worktrees():
    kept = worktree("a", name="kept-5643b53b", age=30 * 86400)
    young = worktree("a", name="%s-%d" % (SHA_B, NOW - 3600), age=3600)
    edge = worktree("a", name="%s-%d" % (SHA_B, NOW - 22200), age=22200)
    odd = worktree("a", name="cut-39-worktree", age=30 * 86400)
    inside = worktree("a", name="%s-%d" % (SHA_C, NOW - 40000), age=40000, nproc=1, procs=[[77, "cwd", "x"]])
    touched = worktree("a", name="%s-%d" % (SHA_C, NOW - 50000), age=600)        # an old name, written into 10 minutes ago
    orphan = worktree("a")
    i = inv([slot("a", [], [kept, young, edge, odd, inside, touched, orphan])], free=9000 * GB)
    p = J.plan(i, cfg(), refs())
    ok("an orphan row worktree goes (older than the row limit plus the grace, nothing inside, slot idle), whatever the free space",
       paths(p, "remove-worktree") == [orphan["path"]])
    ok("a kept-* worktree is never removed", kept["path"] not in paths(p))
    ok("a worktree younger than the row limit stays", young["path"] not in paths(p))
    ok("a worktree exactly at the row limit plus the grace stays (older than, not as old as)", edge["path"] not in paths(p))
    ok("a worktree under any other name (a release cut's) is never removed", odd["path"] not in paths(p))
    ok("a worktree with a process inside stays", inside["path"] not in paths(p))
    p2 = J.plan(inv([slot("a", [], [dict(orphan, gitdir="")])]), cfg(), refs())
    ok("a row-named folder git does not know as a worktree is never planned (it would have to be rm)", paths(p2) == [])
    ok("an old-named worktree written into recently stays (its newer time counts)", touched["path"] not in paths(p))
    p = J.plan(i, cfg(), refs(rows=[{"tag": "x-aaaaaaaa-b", "slot": "b", "sha8": "aaaaaaaa", "state": "queued"}]))
    ok("a worktree at the commit of a queued row (on any slot) stays", orphan["path"] not in paths(p))
    p = J.plan(i, cfg(), refs(release_sha8=["aaaaaaaa"]))
    ok("a worktree at the commit of a recent release row stays (the release-cut worktree)", orphan["path"] not in paths(p))
    p = J.plan(i, cfg(row_limit_s=40000), refs())
    ok("the row limit comes from the config", paths(p, "remove-worktree") == [])
    p = J.plan(inv([slot("a", [], [dict(orphan, symlink=1)])]), cfg(), refs())
    ok("a symlink is never followed or removed", paths(p) == [])


def t_protect_and_hold():
    t = target("a", used=NOW - 9 * 86400)
    g = target("a", "remote-target-guest", used=NOW - 8 * 86400)
    w = worktree("a")
    lo = leftover(ROOT + "/review_lane-a/remote-target-l6.reclaim-20261211T101500Z")
    i = inv([slot("a", [t, g], [w])], reclaim=[lo])
    for name, pat, gone in (
            ("its absolute path", t["path"], [g["path"], w["path"], lo["path"]]),
            ("a path below the host root", "review_lane-a/remote-target-l6", [g["path"], w["path"], lo["path"]]),
            ("a ~/ path", "~/review_lane-a/remote-target-l6", [g["path"], w["path"], lo["path"]]),
            ("the slot folder above it", ROOT + "/review_lane-a", []),
            ("a pattern", "review_lane-*/remote-target-l6", [g["path"], w["path"], lo["path"]]),
            ("a path inside it", t["path"] + "/debug/keep-me", [g["path"], w["path"], lo["path"]])):
        p = J.plan(i, cfg(protect=[pat]), refs())
        ok("protect file naming %s: the path stays and only the others go" % name, sorted(paths(p)) == sorted(gone))
    p = J.plan(i, cfg(), refs(hold={"review_lane-a/remote-target-l6": ["/rr/HOLD-15239.txt"]}))
    ok("a HOLD file naming the target: it stays", t["path"] not in paths(p) and g["path"] in paths(p))
    p = J.plan(i, cfg(), refs(hold={"review_lane-a": ["/rr/HOLD-15239.txt"]}))
    ok("a HOLD file naming the slot folder: nothing in it goes", paths(p) == [])
    p = J.plan(i, cfg(), refs(hold={w["name"]: ["/rr/HOLD-15239.txt"]}))
    ok("a HOLD file naming a worktree by its last name: it stays", w["path"] not in paths(p) and t["path"] in paths(p))
    ok("hold_needles: the path, every folder above it and a long last name",
       J.hold_needles(w["path"], ROOT) == ["review_lane-a", "review_lane-a/remote-wt", "review_lane-a/remote-wt/" + w["name"], w["name"]])
    bad = target("a", used=NOW - 9 * 86400)
    bad["path"] = ROOT + "/review_lane-a/../../etc"
    ok("a path with .. in it is never a candidate", paths(J.plan(inv([slot("a", [bad])]), cfg(), refs())) == [])
    out = target("a", used=NOW - 9 * 86400)
    out["path"] = "/var/lib/remote-target-l6"
    ok("a path outside the host root is never a candidate", paths(J.plan(inv([slot("a", [out])]), cfg(), refs())) == [])


def t_leftovers_first():
    lo1 = leftover(ROOT + "/review_lane-b/remote-target-l6.reclaim-20261211T101500Z")
    lo2 = leftover(ROOT + "/nostromo-l3-x.reclaim-20261212T000000Z")
    busy = leftover(ROOT + "/review_lane-c/remote-target-l6.reclaim-20261212T120000Z", nproc=1)
    notours = leftover(ROOT + "/review_lane-c/remote-target-l6.reclaim-old")
    t = target("a", used=NOW - 9 * 86400)
    i = inv([slot("a", [t], [worktree("a")]), slot("b", [], lock1="busy", lock2="busy")], families=[family("ucheck-6ee02e1027b3")],
            reclaim=[lo1, busy, lo2, notours])
    p = J.plan(i, cfg(allow=["ucheck-6ee02e1027b3"]), refs())
    acts = [a["action"] for a in p if a["act"]]
    ok("leftovers (*.reclaim-<stamp>) are first of all, then worktrees, then allowed families, then targets",
       acts == ["delete-leftover", "delete-leftover", "remove-worktree", "remove-family", "clean-target"])
    ok("a leftover inside a BUSY slot still goes (nothing can use a folder renamed aside)", lo1["path"] in paths(p))
    ok("a leftover a process names (its delete is running) is left to it", busy["path"] not in paths(p))
    ok("a name that is not the cleaner's own stamp is not a leftover", notours["path"] not in paths(p))
    p = J.plan(inv(reclaim=[lo1], free=9000 * GB), cfg(), refs(rows_ok=False))
    ok("leftovers go whatever the free space, and without the store", paths(p) == [lo1["path"]])


def t_stale_families():
    f = family("nostromo-l3-b")
    p = J.plan(inv(families=[f]), cfg(), refs())
    ok("a stale family (unreferenced, no process, idle 30 days) is LISTED for its owner and not removed",
       [a["action"] for a in p] == ["needs-owner-confirmation"] and paths(p) == [] and p[0]["act"] is False)
    for allow in ("nostromo-l3-b", ROOT + "/nostromo-l3-b", "~/nostromo-l3-b", ROOT + "/nostromo-l3-b/"):
        p = J.plan(inv(families=[f]), cfg(allow=[allow]), refs())
        ok("named in the allow file as %s: it is removed" % allow, paths(p, "remove-family") == [f["path"]])
    A = ["nostromo-l3-b"]
    ref = {"nostromo-l3-b": [{"file": "/rr/slotb-q.sh", "line": 2, "kind": "literal"}]}
    ok("referenced by a live script: stays, even when allowed", J.plan(inv(families=[f]), cfg(allow=A), refs(paths=ref)) == [])
    ref["nostromo-l3-b"][0]["kind"] = "templated"
    p = J.plan(inv(families=[f]), cfg(), refs(paths=ref))
    ok("a script that only BUILDS names of its shape (~/nostromo-l3-$x, nostromo-*): listed for its owner with that line as a caveat, not removed",
       [a["action"] for a in p] == ["needs-owner-confirmation"] and "CAVEAT: /rr/slotb-q.sh:2 builds names of this shape" in p[0]["reason"] and p[0]["evidence"]["shape_named_at"] == "/rr/slotb-q.sh:2")
    ok("... and removed once its owner names it in the allow file", paths(J.plan(inv(families=[f]), cfg(allow=A), refs(paths=ref)), "remove-family") == [f["path"]])
    both = {"nostromo-l3-b": [{"file": "/rr/x.sh", "line": 9, "kind": "templated"}, {"file": "/rr/slotb-q.sh", "line": 2, "kind": "literal"}]}
    ok("a literal reference beside a built one still blocks", J.plan(inv(families=[f]), cfg(allow=A), refs(paths=both)) == [])
    ok("the reference grep not complete: nothing is called unreferenced", J.plan(inv(families=[f]), cfg(allow=A), refs(complete=False)) == [])
    ok("a process naming it: stays", J.plan(inv(families=[dict(f, nproc=2)]), cfg(allow=A), refs()) == [])
    ok("file activity 6 days ago: stays (stale is 7 days)", J.plan(inv(families=[family("nostromo-l3-b", idle_days=6)]), cfg(allow=A), refs()) == [])
    ok("its newest time unread: stays", J.plan(inv(families=[dict(f, newest=None)]), cfg(allow=A), refs()) == [])
    ok("in the protect file as well as the allow file: protect wins", J.plan(inv(families=[f]), cfg(allow=A, protect=["nostromo-l3-b"]), refs()) == [])
    ok("named in a HOLD file: stays", J.plan(inv(families=[f]), cfg(allow=A), refs(hold={"nostromo-l3-b": ["/rr/HOLD-1.txt"]})) == [])
    for never in ("locks", "review_lane", "train-v3", "sample_project"):
        ok("the never list: %s is not a candidate even when stale, unreferenced and allowed" % never,
           J.plan(inv(families=[family(never)]), cfg(allow=[never]), refs()) == [])
    live = slot("a", [target("a")])
    ok("a slot with a lock is never a stale family, however old", J.plan(inv([dict(live, newest=NOW - 99 * 86400)], free=9000 * GB), cfg(allow=["review_lane-a"]), refs()) == [])
    nolock = slot("z", [target("z")], lock1="missing", lock2="missing", newest=NOW - 99 * 86400)
    p = J.plan(inv([nolock], free=1000 * GB), cfg(), refs())
    ok("a slot-shaped folder with NO lock file falls out by the same test: listed as a stale family, its target not budget-cleaned",
       [a["action"] for a in p] == ["needs-owner-confirmation"])
    ok("an age alone never deletes: the old family with nothing else wrong is still only listed", paths(J.plan(inv(families=[family("x-old", idle_days=900)]), cfg(), refs())) == [])


def t_scopes():
    lo = leftover(ROOT + "/review_lane-a/remote-target-l6.reclaim-20261211T101500Z")
    tg, w = target("a", used=NOW - 9 * 86400), worktree("a")
    i = inv([slot("a", [tg], [w])], families=[family("nostromo-l3-b")], reclaim=[lo], offload=[okey("l4-wt15000-95d12cf8")], centries=[arm(15000)],
            tmp=[{"dir": "/tmp", "removable": 5, "in_use": 0, "kept_by_name": 0}])
    d = dict(J.DEFAULTS, protect=[], allow=["nostromo-l3-b"], _ignored=[])
    ok("the shipped policy enables ONLY reclaim, offload and gatearm", J.DEFAULTS["scopes"].split() == ["reclaim", "offload", "gatearm"] and J.scopes_on(d) == ["reclaim", "offload", "gatearm"])
    p = J.plan(i, d, refs())
    ok("with the shipped policy a pass is exactly those three, in that order: the leftover, the offload key, the arm worktree",
       [(a["scope"], a["action"]) for a in p] == [("reclaim", "delete-leftover"), ("offload", "remove-offload"), ("gatearm", "remove-gatearm")])
    ok("... no warm target, no row worktree, no family and no temp entry is planned or listed", not [a for a in p if a["action"] in ("clean-target", "remove-worktree", "remove-family", "needs-owner-confirmation", "clean-tmp")])
    k = dict(J._judge(i, d, refs())[1])
    ok("... and each scope that is off says how much it left unplanned", all("(scope %s)" % x in k for x in ("worktrees", "owners", "budget", "tmp")) and "is OFF: 1 path(s)" in k["(scope budget)"])
    p = J.plan(i, dict(d, scopes="all"), refs())
    ok("every scope on: reclaim, offload, gatearm, worktrees, owners, budget, tmp, in that order",
       [a["scope"] for a in p] == ["reclaim", "offload", "gatearm", "worktrees", "owners", "budget", "tmp"])
    for one in J.SCOPES:
        p = J.plan(i, dict(d, scopes=one), refs())
        ok("scope %s alone plans only its own kind" % one, len(p) == 1 and p[0]["scope"] == one)
    ok("scopes are written with spaces or commas", J.scopes_on(dict(d, scopes="tmp,reclaim")) == ["reclaim", "tmp"])
    try:
        J.scopes_on(dict(d, scopes="reclaim everything"))
        ok("a word that is no scope is refused, not skipped", False)
    except ValueError:
        ok("a word that is no scope is refused, not skipped", True)
    ok("no scope on: nothing is planned", J.plan(i, dict(d, scopes=""), refs()) == [])
    ok("the lane-3 prefix is protected in the shipped policy", J.DEFAULTS["offload_protect"] == "l3*"
       and J.plan(inv(offload=[okey("l3-wt15000-95d12cf8")]), d, refs()) == [] and len(J.plan(inv(offload=[okey("l4-wt15000-95d12cf8")]), d, refs())) == 1)


def t_gatearm():
    dead, older = arm(15000, idle_h=30), arm(14000, idle_h=300)
    young, edge = arm(15001, idle_h=23), arm(15002, idle_h=24)
    inside = arm(15003, nproc=1, procs=[[9, "cwd", ROOT + "/gatearm/wt-15003-par/backend"]])
    openf = arm(15004, nproc=1, procs=[[9, "fd", ROOT + "/gatearm/wt-15004-par"]])
    unit, marker = arm(15954), arm(16323)
    plain = arm(15005, gitdir="")
    warm = arm(0, name="wt-l9-embedwarm", idle_h=500)
    other = arm(0, name="wt-offslot-7", idle_h=500)
    i = inv(centries=[dead, young, inside, older, openf, unit, marker, plain, warm, other, edge], free=9000 * GB)
    arms = {"ok": True, "units": {15954: "l6-aa-15954-2681169d.service"}, "unparsed": [], "markers": {16323: 120}}
    r = refs(arms=arms, paths={"wt-l9-embedwarm": [{"file": "/stage89/embed-warm.sh", "line": 4, "kind": "literal"}]})
    p = J.plan(i, cfg(), r)
    ok("dead arm worktrees go on every pass, whatever the free space, oldest first; a name that is not wt-<PR>-par follows the same rule",
       paths(p, "remove-gatearm") == [other["path"], older["path"], dead["path"]])
    ok("an arm worktree written 23 h ago stays; one written exactly 24 h ago stays", young["path"] not in paths(p) and edge["path"] not in paths(p))
    ok("one with a process cwd inside stays", inside["path"] not in paths(p))
    ok("one with a file held open inside stays", openf["path"] not in paths(p))
    ok("one whose PR has an arm unit active on the fleet box stays", unit["path"] not in paths(p))
    ok("one whose PR was armed 120 s ago (rr/guest-state/armed-<PR>-*) stays", marker["path"] not in paths(p))
    ok("one git does not know as a worktree is left for a hand look (never rm)", plain["path"] not in paths(p))
    ok("one a live script names outright (lane 9's wt-l9-embedwarm) stays", warm["path"] not in paths(p))
    ok("the arm units not listable: no arm worktree goes", paths(J.plan(i, cfg(), refs(arms={"ok": False}))) == [])
    ok("an active arm unit whose PR cannot be read: no arm worktree goes", paths(J.plan(i, cfg(), refs(arms=dict(arms, unparsed=["l6-arm-all.service"])))) == [])
    ok("the reference grep not complete: no arm worktree goes", paths(J.plan(i, cfg(), refs(arms=arms, complete=False))) == [])
    ok("in the protect file: stays", dead["path"] not in paths(J.plan(i, cfg(protect=["gatearm/wt-15000-par"]), r)))
    ok("the whole folder in the protect file: none goes", paths(J.plan(i, cfg(protect=["gatearm"]), r)) == [])
    ok("the idle limit comes from the config", paths(J.plan(i, cfg(gatearm_idle_h=400), r)) == [other["path"]])
    ok("the folder itself is never a stale family, allowed or not", J.plan(inv(families=[family("gatearm", idle_days=90)]), cfg(allow=["gatearm"]), refs()) == [])
    a = [x for x in p if x["path"] == dead["path"]][0]
    ok("the action carries its evidence: PR, hours idle, no process, no reference, its clone", a["evidence"]["pr"] == 15000 and a["evidence"]["idle_h"] == 30 and a["evidence"]["procs"] == 0
       and a["evidence"]["clone"].startswith(ROOT + "/sample_project/.git/worktrees/"))
    tgt = arm(0, name="target-sampleci-embed", kind="target", top_mtime=NOW - 20 * 86400, fp_mtime=NOW - 20 * 86400, gitdir="", bytes=8 * GB)
    st = target("a", used=NOW - 9 * 86400)
    p = J.plan(inv([slot("a", [st])], centries=[tgt], free=4000 * GB), cfg(), refs())
    ok("a cargo target in the folder (target-sampleci-embed) is a BUDGET candidate, never an arm worktree: over 50% used it goes in its turn",
       paths(p, "clean-target") == [tgt["path"], st["path"]] and paths(p, "remove-gatearm") == [])
    ok("... not under 50% used, and not while a process names it", paths(J.plan(inv(centries=[tgt], free=9000 * GB), cfg(), refs())) == []
       and paths(J.plan(inv(centries=[dict(tgt, nproc=1)], free=4000 * GB), cfg(), refs())) == [])
    # the live arms, read on the fleet box
    real = J.list_arm_units
    gs = os.path.join(T.RR, "guest-state")
    os.makedirs(gs, exist_ok=True)
    for n, age_s in (("armed-16323-b8f3a6a1", 100), ("armed-16323-c1e1ef65", 5000), ("armed-9539-09d2fddb", 5000), ("armed-junk", 1)):
        open(os.path.join(gs, n), "w").close()
        os.utime(os.path.join(gs, n), (time.time() - age_s,) * 2)
    try:
        J.list_arm_units = lambda c: ["l6-aa-15954-2681169d.service", "l6-guestarm-16350-a59c5700-x.service", "l6-arm-watch.service"]
        st_ = J.arm_state(cfg())
        ok("arm_state: the PR of each active arm unit, the units whose PR cannot be read, and the PRs armed in the last 600 s",
           st_["ok"] and st_["units"] == {15954: "l6-aa-15954-2681169d.service", 16350: "l6-guestarm-16350-a59c5700-x.service"}
           and st_["unparsed"] == ["l6-arm-watch.service"] and list(st_["markers"]) == [16323] and 95 <= st_["markers"][16323] <= 110)
        J.list_arm_units = lambda c: None
        ok("arm_state: systemd not answering is not 'no arms'", J.arm_state(cfg())["ok"] is False)
    finally:
        J.list_arm_units = real
    shutil.rmtree(gs)


def t_arm_units_are_read():
    real = T.run
    listing = ("l6-aa-15954-2681169d.service loaded active running [systemd-run] bash arm-first-seq-noc.sh 15954:f3f2\n"
               "l6-aa-15989-284b318a.service loaded activating start x\n"
               "l6-guestarm-16001-aaaa.service loaded inactive dead x\n"
               "l6-arm-16002-bbbb.service loaded failed failed x\n\n")
    seen = []
    try:
        T.run = lambda cmd, timeout=0, **kw: (seen.append(cmd), (0, listing, ""))[1]
        got = J_list_arm_units(cfg())
        ok("the arm units are read with a read-only systemctl --user list-units for the three patterns", seen[0][:3] == ["systemctl", "--user", "list-units"]
           and seen[0][-3:] == ["l6-guestarm-*", "l6-aa-*", "l6-arm-*"] and not any(w in seen[0] for w in ("start", "stop", "enable", "restart", "disable")))
        ok("a unit that is active or starting is a live arm; an inactive or failed one is not", got == ["l6-aa-15954-2681169d.service", "l6-aa-15989-284b318a.service"])
        T.run = lambda cmd, timeout=0, **kw: (1, "", "Failed to connect to bus")
        ok("systemd not answering: None, never an empty list", J_list_arm_units(cfg()) is None)
    finally:
        T.run = real


def t_owners_and_kept_worktrees():
    ev = [{"name": "rampg-evidence", "path": ROOT + "/rampg-evidence", "mtime": NOW - 12 * 86400, "symlink": 0, "nproc": 0, "procs": [], "bytes": 93 * GB, "size_note": "ok"},
          {"name": "review_lane/lab-deb", "path": ROOT + "/review_lane/lab-deb", "mtime": NOW - 9 * 86400, "symlink": 0, "nproc": 0, "procs": [], "bytes": 18 * GB, "size_note": "ok"},
          {"name": "review_lane/raw", "path": ROOT + "/review_lane/raw", "mtime": NOW - 60, "symlink": 0, "nproc": 3, "procs": [], "bytes": None, "size_note": "not measured"}]
    i = inv(families=[family("rampg-evidence", idle_days=12), family("review_lane", idle_days=0)], evidence=ev, free=9000 * GB)
    p = J.plan(i, cfg(), refs())
    ok("the evidence folders are LISTED for their owner with sizes, each once (the top-level one through the family rule), and none is removed",
       sorted(a["path"] for a in p) == sorted(e["path"] for e in ev) and all(a["action"] == "needs-owner-confirmation" and a["act"] is False for a in p))
    ok("one that is in use says so in its line", "IN USE now: 3 process(es)" in [a for a in p if a["path"].endswith("/raw")][0]["reason"])
    ref = {"rampg-evidence": [{"file": "/rr/capture.sh", "line": 3, "kind": "literal"}]}
    p = J.plan(i, cfg(allow=["rampg-evidence", "lab-deb", "review_lane/lab-deb"]), refs(paths=ref))
    ok("a listed folder a live script still names is listed all the same, and is not removed even when allowed",
       [a["action"] for a in p if a["path"].endswith("rampg-evidence")] == ["needs-owner-confirmation"])
    ok("a listed folder inside the row logs' folder is only ever listed: the allow file does not reach inside ~/review_lane", paths(p) == [])
    p = J.plan(i, cfg(allow=["rampg-evidence"]), refs())
    ok("the top-level one, unreferenced and named in the allow file, is removed", paths(p, "remove-family") == [ROOT + "/rampg-evidence"])
    ok("in the protect file: not even listed", ROOT + "/rampg-evidence" not in [a["path"] for a in J.plan(i, cfg(protect=["rampg-evidence"]), refs())])
    ok("the row logs' folder itself is still never a candidate", ROOT + "/review_lane" not in [a["path"] for a in p])
    # kept worktrees: their own family, counted, never removed; the slot's target may go and the tree stays
    k1 = worktree("a", name="kept-5643b53b", age=3600, bytes=11 * GB // 10)
    k2 = worktree("a", name="kept-62bf620e", age=3600, bytes=None)
    kb = worktree("b", name="kept-5643b53b", age=3600, bytes=None)
    tg = target("a", used=NOW - 9 * 86400)
    i = inv([slot("a", [tg], [k1, k2, worktree("a")]), slot("b", [], [kb], lock1="busy", lock2="busy")])
    ok("kept worktrees are counted as their own family: 3 on 2 slots, 1 measured, 1.1 GB", J.kept_worktrees(i) == {"count": 3, "slots": 2, "measured": 1, "bytes": 11 * GB // 10})
    p = J.plan(i, cfg(), refs())
    ok("a slot's target is wiped and its kept worktrees stay in place (the runner re-makes or reuses them by its own .built rule)",
       tg["path"] in paths(p) and not [x for x in paths(p) if "/kept-" in x])
    dead = slot("z", [target("z")], [worktree("z", name="kept-5643b53b", age=99 * 86400)], lock1="missing", lock2="missing", newest=NOW - 99 * 86400)
    p = J.plan(inv([dead]), cfg(allow=["review_lane-z"]), refs())
    ok("a kept worktree whose slot folder is itself a dead family follows the family: the family goes whole when allowed, the tree is not planned by itself",
       [(a["action"], a["path"]) for a in p if a["act"]] == [("remove-family", ROOT + "/review_lane-z")])


def t_budget_longest_idle_slot_first():
    # slot x: a row ended an hour ago (its lock and its kept tree's .built say so); its guest target was last built into 9 days ago
    x_l6, x_guest = target("x", used=NOW - 3600, size=100 * GB), target("x", "remote-target-guest", used=NOW - 9 * 86400, size=20 * GB)
    y_l6 = target("y", used=NOW - 3 * 86400, size=100 * GB)
    z_l6 = target("z", used=NOW - 6 * 86400, size=100 * GB)
    sx = slot("x", [x_l6, x_guest], lock_mtime=NOW - 3600, built=NOW - 3600)
    sy = slot("y", [y_l6], lock_mtime=NOW - 3 * 86400, built=NOW - 3 * 86400)
    sz = slot("z", [z_l6], lock_mtime=NOW - 600, built=NOW - 6 * 86400)          # its target is old, but its lock moved 10 minutes ago
    p = J.plan(inv([sx, sy, sz], free=1000 * GB), cfg(), refs())
    ok("the budget takes the slot that has been idle LONGEST first, then within a slot the target least recently built into: y, then x's guest, x's l6, then z",
       paths(p, "clean-target") == [y_l6["path"], x_guest["path"], x_l6["path"], z_l6["path"]])
    ok("a slot's last use is the newest of its lock's time, its kept trees' .built marks and its targets' times",
       (J.slot_last_used(sx), J.slot_last_used(sy), J.slot_last_used(sz)) == (NOW - 3600, NOW - 3 * 86400, NOW - 600) and J.slot_last_used(slot("q")) is None)
    a = [q for q in p if q["path"] == y_l6["path"]][0]
    ok("the action says how long its slot has been idle", a["evidence"]["slot_idle_s"] == 3 * 86400 and "its slot idle for 259200 s" in a["reason"])
    p = J.plan(inv([sx, sy], free=4950 * GB), cfg(), refs())
    ok("... and stops as soon as the restore line is projected: only the longest-idle slot is cooled", paths(p, "clean-target") == [y_l6["path"], x_guest["path"], x_l6["path"]][:3]
       and paths(J.plan(inv([sx, sy], free=5450 * GB), cfg(), refs()), "clean-target") == [])
    held = slot("y", [y_l6], lock1="busy", lock2="busy", lock_line="REUSE-HOLD marker REUSE-HOLD-Y")
    ok("a slot under a REUSE-HOLD reads busy and is treated as live", y_l6["path"] not in paths(J.plan(inv([sx, held], free=1000 * GB), cfg(), refs())))


def t_guest_target_only_after_a_day_without_a_write():
    # the observer, 25 Dec 2026 06:15 AEDT: 23 h ago stays, 25 h goes, a slot with a live row stays whatever the age
    H = 3600
    g = lambda s, h, **kw: target(s, "remote-target-guest", used=NOW - h * H, size=20 * GB, **kw)
    c = cfg(guest_idle_h=24)
    young, old = g("a", 23), g("b", 25)
    live, waits, picked, rowed = g("c", 400), g("d", 400), g("e", 400), g("f", 400)
    warm = target("h", used=NOW - 9 * 86400, size=30 * GB)
    S = [slot("a", [young], lock_mtime=NOW - 9 * 86400), slot("b", [old], lock_mtime=NOW - 2 * H), slot("c", [live], lock1="busy", lock2="busy", lock_line="HOLDER x"),
         slot("d", [waits], nproc=1, procs=[7]), slot("e", [picked]), slot("f", [rowed]), slot("h", [warm], lock_mtime=NOW - 9 * 86400)]
    r = refs(picked={"e": 60}, rows=[{"slot": "f", "tag": "x-12345678-f", "state": "running"}])
    acts, kept = J._judge(inv(S, free=1000 * GB), c, r)
    kept, got = dict(kept), paths(acts, "clean-target")
    ok("GUEST: written 23 h ago stays, and the reason says so", young["path"] not in got and "goes only after 24 h" in kept.get(young["path"], ""))
    ok("GUEST: 25 h without a write goes, before every other warm target, though its slot was used 2 h ago", got == [old["path"], warm["path"]])
    ok("GUEST: a slot with a lock holder, a process, a fresh pick or a running row keeps it whatever its age", all("its slot is in use" in kept.get(t["path"], "") for t in (live, waits, picked, rowed)))
    ok("GUEST: exactly 24 h goes, one second less stays", paths(J.plan(inv([slot("a", [g("a", 24)])], free=1000 * GB), c, refs())) != []
       and paths(J.plan(inv([slot("a", [dict(g("a", 24), top_mtime=NOW - 24 * H + 1)])], free=1000 * GB), c, refs())) == [])
    ok("GUEST: a last write that was not read keeps it", paths(J.plan(inv([slot("a", [dict(g("a", 99), top_mtime=0, fp_mtime=0)])], free=1000 * GB), c, refs())) == [])
    ok("GUEST: under the 50% line nothing goes", paths(J.plan(inv([slot("b", [old])], free=5100 * GB), c, refs())) == [])
    ok("GUEST: with 0 (the default) it is a warm target like any other", J.DEFAULTS["guest_idle_h"] == 0 and paths(J.plan(inv([slot("a", [young])], free=1000 * GB), cfg(), refs())) == [young["path"]])
    ok("GUEST: the l6 target of an idle slot is judged as before", paths(J.plan(inv([slot("a", [target("a", used=NOW - 60), young])], free=1000 * GB), c, refs())) == [target("a")["path"]])


def t_offload_keys():
    dead, older = okey("l3-wt15000-95d12cf8", idle_h=30), okey("l1-wt14000-11112222", idle_h=300)
    young = okey("l2-wt16000-33334444", idle_h=23)
    edge = okey("l2-wt16001-33335555", idle_h=24)
    busy = okey("l4-wt15500-55556666", nproc=1, procs=[[9, "cwd", ROOT + "/offload/l4-wt15500-55556666/wt"]])
    unread = okey("l5-wt15600-77778888", newest=None)
    locked = okey("l5-wt15700-9999aaaa")
    link = okey("l5-wt15800-bbbbcccc", symlink=1)
    i = inv(offload=[dead, young, busy, older, unread, locked, edge, link], free=9000 * GB)
    p = J.plan(i, cfg(), refs(offload_locked=["l5-wt15700-9999aaaa"]))
    ok("dead offload keys go on every pass, whatever the free space (10% used here), oldest first", paths(p, "remove-offload") == [older["path"], dead["path"]])
    ok("a key written 23 h ago stays; one written exactly 24 h ago stays (over 24 h, not at)", young["path"] not in paths(p) and edge["path"] not in paths(p))
    ok("a key a process names stays", busy["path"] not in paths(p))
    ok("a key whose times could not be read stays", unread["path"] not in paths(p))
    ok("a key whose offload lock is held on the fleet box (a run of it is active) stays", locked["path"] not in paths(p))
    ok("a key that is a symlink stays", link["path"] not in paths(p))
    ok("no process, not written for a day, but in the protect file: stays", paths(J.plan(inv(offload=[dead]), cfg(protect=["offload/l3-wt15000-95d12cf8"]), refs())) == [])
    ok("... or named in a HOLD file: stays", paths(J.plan(inv(offload=[dead]), cfg(), refs(hold={"offload/l3-wt15000-95d12cf8": ["/rr/HOLD-1.txt"]}))) == [])
    ok("a key a live script names outright stays (rr, the slot scripts, the lanes' launchers)",
       paths(J.plan(inv(offload=[dead]), cfg(), refs(paths={"l3-wt15000-95d12cf8": [{"file": "/tmp/lane_six/postcut-rows-1.sh", "line": 9, "kind": "literal"}]}))) == [])
    ok("the reference grep not complete: no key is called unnamed", paths(J.plan(inv(offload=[dead]), cfg(), refs(complete=False))) == [])
    for pat, stays in (("l3-wt15000-95d12cf8", True), ("l3*", True), ("l3-wt15*", True), ("l1*", False), ("l3", False), ("3-wt15000*", False)):
        got = paths(J.plan(inv(offload=[dead]), cfg(protect=[pat]), refs())) == []
        ok("protect file entry %r: the key l3-wt15000-95d12cf8 %s" % (pat, "stays" if stays else "goes (an exact key or a prefix ending in * only)"), got == stays)
    ok("offload_protect in the policy works the same way", paths(J.plan(inv(offload=[dead, older]), cfg(offload_protect="l3*"), refs())) == [older["path"]])
    ok("the offload folder as a whole is never a stale family, even when the allow file names it",
       J.plan(inv(families=[family("offload", idle_days=90)]), cfg(allow=["offload"]), refs()) == [])
    ok("the idle limit comes from the config", paths(J.plan(i, cfg(offload_idle_h=400), refs())) == [])
    a = [x for x in p if x["path"] == dead["path"]][0]
    ok("the action carries its evidence: no process, no reference, hours idle, the lock free, how its wt goes",
       a["evidence"] == {"procs": 0, "references": 0, "idle_h": 30, "offload_lock": "free", "wt": "git worktree"})
    d = os.path.join(TMP, "fleet-locks")
    os.makedirs(d, exist_ok=True)
    c = cfg(offload_lock_fmt=os.path.join(d, "offload-{key}.lock"))
    open(J.offload_lock("k-free", c), "w").close()
    open(J.offload_lock("k-held", c), "w").close()
    import fcntl
    h = open(J.offload_lock("k-held", c))
    fcntl.flock(h, fcntl.LOCK_EX)
    ok("offload_locked: a key whose lock file is flock-held is busy; a free lock file and no lock file are not", J.offload_locked(["k-free", "k-held", "k-none"], c) == {"k-held"})
    ok("... and reading it makes no lock file", not os.path.exists(J.offload_lock("k-none", c)))
    held, busy_ = J.hold_offload_locks(["k-free", "k-held", "k-none"], c)
    ok("an apply pass TAKES the lock of each key it will remove (as offload.sh would) and leaves a held one alone", sorted(held) == ["k-free", "k-none"] and busy_ == {"k-held"})
    ok("... so an offload run that starts meanwhile finds its key's lock held and waits", J.offload_locked(["k-free", "k-none"], c) == {"k-free", "k-none"})
    for fd in held.values():
        os.close(fd)
    ok("... and finds it free again when the pass is over", J.offload_locked(["k-free", "k-none"], c) == set())
    h.close()


def t_temp_folders():
    t = {"dir": "/tmp", "removable": 31000, "in_use": 40, "kept_by_name": 12, "odd_names": 1, "cap": 20000, "families": [["sample_project-test-builder-N", 30000]],
         "oldest": ["vkd-1", "vkd-2"]}
    v = {"dir": "/var/tmp", "removable": 0, "in_use": 0, "kept_by_name": 3, "odd_names": 0, "cap": 20000, "families": [], "oldest": []}
    p = J.plan(inv(tmp=[t, v], free=9000 * GB), cfg(), refs())
    ok("a temp folder with dead entries gets one batch on every pass, whatever the free space; one with none gets nothing",
       [(a["action"], a["path"], a["count"]) for a in p] == [("clean-tmp", "/tmp", 20000)])
    ok("the batch is capped (20,000 of 31,000) and says so", "20000 of 31000 dead entries" in p[0]["reason"])
    ok("the cap comes from the config", J.plan(inv(tmp=[t]), cfg(tmp_batch=500), refs())[0]["count"] == 500)
    ok("a folder that is not one of the config's temp folders is never planned", J.plan(inv(tmp=[dict(t, dir="/dev/shm")]), cfg(), refs()) == [])
    lo, w, tg = leftover(ROOT + "/x.reclaim-20261211T101500Z"), worktree("a"), target("a", used=NOW - 9 * 86400)
    p = J.plan(inv([slot("a", [tg], [w])], reclaim=[lo], offload=[okey("l3-a-00000001")], tmp=[t]), cfg(), refs())
    ok("the order of a pass: leftovers, dead offload keys, orphan worktrees, warm targets, then the temp batch last",
       [a["action"] for a in p if a["act"]] == ["delete-leftover", "remove-offload", "remove-worktree", "clean-target", "clean-tmp"])
    ok("a temp batch says how many sockets, fifos and lock files it left", J.plan(inv(tmp=[dict(t, special=7)]), cfg(), refs())[0]["evidence"]["sockets_fifos_locks"] == 7)
    backlog = [okey("l3-wt%05d-95d12cf8" % n, idle_h=100 + n) for n in range(309)]
    p = J.plan(inv(offload=backlog, tmp=[t], free=9000 * GB), cfg(), refs())
    ok("a backlog of 309 dead offload keys: 200 go this pass, 109 are deferred, and the temp batch still goes (it is outside the cap)",
       len(paths(p, "remove-offload")) == 200 and sum(1 for a in p if a["action"] == "deferred") == 109 and paths(p, "clean-tmp") == ["/tmp"])
    for bad in ("/dev/shm", "/dev/shm/x", "/", "/proc", "/sys/fs", "/run", "/home", "/tmp/../etc", "tmp", "/tmp; rm -rf /"):
        try:
            J.tmp_dirs(cfg(tmp_dirs="/tmp " + bad))
            ok("the temp folder %r is refused whatever the config says" % bad, False)
        except ValueError:
            ok("the temp folder %r is refused whatever the config says" % bad, True)
    ok("/tmp and /var/tmp are the defaults", J.tmp_dirs(cfg()) == ["/tmp", "/var/tmp"])
    s = J.apply_script(cfg(), [{"action": "clean-tmp", "act": True, "path": "/tmp"}, {"action": "clean-tmp", "act": True, "path": "/dev/shm"},
                               {"action": "clean-tmp", "act": True, "path": "/home/builduser"}], keep_names=set())
    ok("the apply script carries a temp batch only for one of the temp folders", s.split("<<'JANITOR_ACTIONS'\n", 1)[1].split("\nJANITOR_ACTIONS", 1)[0] == "tmp\t/tmp")
    s = J.apply_script(cfg(), [{"action": "clean-tmp", "act": True, "path": "/tmp"}], keep_names=None)
    ok("without the list of names live scripts use, no temp batch is sent and the script knows no temp folder", "tmp\t/tmp" not in s and "TMP_DIRS=''" in s)
    ok("a keep pattern is a whole-name match", J._glob_rx("l6-rampg-fresh.*") == "^l6-rampg-fresh[.].*$" and re.match(J._glob_rx("l6cap*"), "l6cap.lock") and not re.match(J._glob_rx("eic-*"), "xeic-1")
       and not re.match(J._glob_rx("l6-rampg-fresh.*"), "l6-rampg-freshX1"))
    ok("the default keep list is the ordered one", J.DEFAULTS["tmp_keep"].split() == ["l6-rampg*", "l6-arm_worker-*", "l6cap*", "l6-rampg-fresh.*", "eic-*", "systemd-private-*", "ssh-*"])
    # the names a live script names outright
    d = os.path.join(TMP, "keepgrep")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "a.sh"), "w").write(
        "export SAMPLECI_TEST_LANE_LOCK_ROOT=/tmp/test-lanes\n. /var/tmp/build-train/ec2/env.sh\nD=$(mktemp -d /tmp/sample_project-test-builder-XXXXXX)\n"
        "L=/tmp/l6o.$$; M=/tmp/vkd-$N; ls /tmp/vkstage-*; cat /tmp/fsl-gate.${x}; flock /tmp/arm.lock true; ls ~/tmp/notthis; cat /tmp/dot.\n")
    open(os.path.join(d, "b.sh.bak-1"), "w").write("cat /tmp/from-a-backup\n")
    names, prefixes, whole = J.tmp_keep_names(cfg(), roots=[{"name": "t", "dir": d, "globs": ("*.sh",), "recursive": False}])
    ok("names a live script names outright are kept: /tmp/test-lanes, /var/tmp/build-train, /tmp/arm.lock", names == {"test-lanes", "build-train", "arm.lock", "dot"} and whole)
    ok("the fixed start of a name a script BUILDS is kept as a prefix (mktemp's XXXXXX, $$, $N, a glob, ${x})",
       prefixes == {"sample_project-test-builder-", "l6o.", "vkd-", "vkstage-", "fsl-gate."})
    ok("~/tmp/x is not /tmp/x, and a backup copy is not read", "notthis" not in names and "from-a-backup" not in names)
    open(os.path.join(d, "c.sh"), "w").write("rm -f /tmp/$x /tmp/a$y /tmp/ab*\n")
    ok("a built name whose fixed start is under 3 letters says nothing and is left out", J.tmp_keep_names(cfg(), roots=[{"name": "t", "dir": d, "globs": ("c.sh",), "recursive": False}])[1] == set())
    sh = J.inventory_script(cfg(), keep_names=(names, prefixes))
    ok("names and prefixes both reach the host script", "\ntest-lanes\n" in sh and "^vkd-.*$" in sh and "^l6o[.].*$" in sh)
    whole = J.tmp_keep_names(cfg(), roots=[{"name": "gone", "dir": os.path.join(d, "none"), "globs": ("*.sh",), "recursive": False}])[2]
    ok("a folder of the grep missing: not whole (the temp folders are then not cleaned)", whole is False)
    ok("with the tmp scope off the host script knows no temp folder, whatever names it is given", "TMP_DIRS=''" in J.inventory_script(cfg(scopes="reclaim offload gatearm"), keep_names=(names, prefixes)))


def t_row_share_and_config():
    i = inv([slot("%d" % n, []) for n in range(32)])
    ok("a row's share: 45% of a 10,000 GB disk less 500 GB, over 32 slots = 125 GB for both targets", J.row_share_bytes(i, cfg()) == 4000 * GB // 32)
    ok("row_share_gb in the config overrides it", J.row_share_bytes(i, cfg(row_share_gb=120)) == 120 * GB)
    i["host"]["total"] = None
    ok("no disk size, no share", J.row_share_bytes(i, cfg()) is None)
    p = os.path.join(TMP, "conf")
    open(p, "w").write("# comment\nstart_used_pct = 60\nrestore_used_pct=52   # trailing\nload_max = high\nfloor = 5\nnever_top = locks x\n")
    c = J.load_config(p)
    ok("the config file overrides a value", c["start_used_pct"] == 60 and c["restore_used_pct"] == 52 and c["never_top"] == "locks x")
    ok("a value of the wrong kind and an unknown key are ignored and named, never applied", c["load_max"] == 80 and "floor" not in c and len(c["_ignored"]) == 2)
    ok("no config file: the defaults", J.load_config(os.path.join(TMP, "none"))["start_used_pct"] == 50)
    ok("the shipped arm-worktree limit is 4 h (observer, 24 Dec 2026)", J.DEFAULTS["gatearm_idle_h"] == 4)
    ok("the defaults are the ordered policy: row limit 21,600 s plus 600 s, stale 7 days, offload keys and temp entries dead after 24 h, 20,000 temp entries a pass",
       (J.DEFAULTS["row_limit_s"], J.DEFAULTS["worktree_grace_s"], J.DEFAULTS["stale_days"], J.DEFAULTS["offload_idle_h"], J.DEFAULTS["tmp_idle_h"], J.DEFAULTS["tmp_batch"]) == (21600, 600, 7, 24, 24, 20000))


def t_reference_grep():
    d = os.path.join(TMP, "grep")
    os.makedirs(d, exist_ok=True)
    w = lambda n, s: open(os.path.join(d, n), "w").write(s)   # noqa: E731
    w("a.sh", "cd /home/builduser/nostromo-l3-b/remote-clone\n")
    w("b.sh", "systemctl --user start train-autoarm\nls ~/nostromo-l3-bb ~/xnostromo-l4-c\n")
    w("c.sh", "rm -rf ~/nostromo-l5-c.reclaim-20261211T101500Z\n")
    w("d.sh", "\n\nfor x in a b; do du -s $HOME/nostromo-l2-$x; done\n")
    w("e.sh.bak-20261201", "cd ~/train-a\n")
    w("f.py", "p = '/home/builduser/ucheck-' + key\nfor f in glob.glob('train-*.json'): pass\n")
    w("g.sh", "see ~/train-q.\n")
    names = ["nostromo-l3-b", "train-a", "nostromo-l4-c", "nostromo-l5-c", "nostromo-l2-q", "ucheck-6ee02e1027b3", "train-q", "l9-scratch"]
    root = {"name": "t", "dir": d, "globs": ("*.sh", "*.py"), "recursive": False}
    files = J._files(root)
    ok("a *.bak* copy is never read", not any(".bak" in f for f in files) and len(files) == 6)
    hits, unread = J.scan_text(files, names, sorted({J.family_prefix(n) for n in names if J.family_prefix(n)}))
    ok("a literal path names the folder", hits.get("nostromo-l3-b", [{}])[0].get("kind") == "literal" and hits["nostromo-l3-b"][0]["line"] == 1)
    ok("train-a is not named by train-autoarm, by a glob that is not a path (train-*.json), nor by a .bak copy", "train-a" not in hits)
    ok("the tail or the head of a longer name is not a reference", "nostromo-l4-c" not in hits)
    ok("<name>.reclaim-<stamp> is not a reference to <name>", "nostromo-l5-c" not in hits)
    ok("a script that builds the name (nostromo-l2-$x) is a templated reference", hits.get("nostromo-l2-q", [{}])[0].get("kind") == "templated" and hits["nostromo-l2-q"][0]["line"] == 3)
    ok("a Python string that builds the path ('/home/builduser/ucheck-' + key) is a templated reference", hits.get("ucheck-6ee02e1027b3", [{}])[0].get("kind") == "templated")
    ok("a name at the end of a sentence is a reference", "train-q" in hits)
    ok("family_prefix", J.family_prefix("nostromo-l3-b") == "nostromo-l3-" and J.family_prefix("offload") is None)
    i = inv(families=[family(n) for n in names])
    r = J.gather_references(i, cfg(), HOST, None, roots=[root, {"name": "gone", "dir": os.path.join(d, "none"), "globs": ("*.sh",), "recursive": False}])
    ok("a reference folder that is missing makes the grep incomplete", r["complete"] is False and r["roots"][1]["error"] == "missing")
    r = J.gather_references(i, cfg(), HOST, None, roots=[root])
    p = J.plan(i, cfg(), r)
    ok("through gather_references and plan: the families a script names outright are not listed; the rest are, two of them with a caveat",
       sorted(a["path"] for a in p) == sorted(ROOT + "/" + n for n in ("train-a", "nostromo-l4-c", "nostromo-l5-c", "l9-scratch", "nostromo-l2-q", "ucheck-6ee02e1027b3"))
       and sorted(a["path"] for a in p if "CAVEAT" in a["reason"]) == sorted(ROOT + "/" + n for n in ("nostromo-l2-q", "ucheck-6ee02e1027b3")))
    open(os.path.join(T.RR, "HOLD-15239.txt"), "w").write("hold: ~/l9-scratch is being read by lane 9\n")
    open(os.path.join(T.RR, "HOLD-14040.released-file-20261211T134434Z.txt"), "w").write("train-a\n")
    open(os.path.join(T.RR, "HOLD-16108.txt.lifted-20261209T080428Z"), "w").write("nostromo-l4-c\n")
    r = J.gather_references(i, cfg(), HOST, None, roots=[root])
    ok("a HOLD file in force is read; a released, lifted or backup one is not", list(r["hold"]) == ["l9-scratch"] and len(r["hold_files"]) == 1)
    ok("the held family drops out of the list", ROOT + "/l9-scratch" not in [a["path"] for a in J.plan(i, cfg(), r)] and ROOT + "/train-a" in [a["path"] for a in J.plan(i, cfg(), r)])
    for f in os.listdir(T.RR):
        os.remove(os.path.join(T.RR, f))


def t_scripts_are_bash_and_take_only_safe_paths():
    c = cfg()
    acts = [{"action": "clean-target", "act": True, "path": ROOT + "/review_lane-a/remote-target-l6"},
            {"action": "clean-target", "act": True, "path": ROOT + "/review_lane-a/x y"},
            {"action": "clean-target", "act": True, "path": ROOT + "/review_lane-a/../../etc"},
            {"action": "clean-target", "act": True, "path": "/etc/passwd"},
            {"action": "clean-target", "act": True, "path": ROOT + "/a\nreclaim\t/etc"},
            {"action": "clean-target", "act": False, "path": ROOT + "/review_lane-b/remote-target-l6"},
            {"action": "needs-owner-confirmation", "act": True, "path": ROOT + "/ucheck-1"}]
    s = J.apply_script(c, acts)
    body = s.split("<<'JANITOR_ACTIONS'\n", 1)[1].split("\nJANITOR_ACTIONS", 1)[0]
    ok("the apply script carries only acting actions with plain paths under the host root", body == "target\t" + ROOT + "/review_lane-a/remote-target-l6")
    for name, text in (("inventory", J.inventory_script(c)), ("apply", s), ("row-check", J.row_check_script(c, "2b", 100 * GB))):
        r = subprocess.run(["bash", "-n"], input=text, capture_output=True, text=True)
        ok("the %s script passes bash -n" % name, r.returncode == 0 and r.stderr == "")
        ok("the %s script has every parameter filled and starts with a bash line" % name, "@@" not in text and text.startswith("#!/usr/bin/env bash\n"))
    code = "\n".join(re.sub(r"(^|\s{2,})#.*$", "", line) for line in J.inventory_script(c).splitlines())     # comments out
    writers = re.findall(r"(?:^|[;&|({]|\bthen|\bdo|\belse|\$\()\s*(?:timeout \S+ |\"\$\{IDLE\[@\]\}\" )*(rm|mv|cp|ln|git|mkdir|rmdir|touch|tee|chmod|truncate|dd|install|sed -i)\b", code, re.M)
    rest = code
    for harmless in ("2>&1", "2>/dev/null", ">/dev/null", " -> ", "(v > m)", "m > 0", "(n > 1 ?", "f[x] > f[best]"):      # to /dev/null, the "->" of ls -l, awk's comparisons
        rest = rest.replace(harmless, "")
    redirects = [x.strip()[:60] for x in rest.splitlines() if ">" in x]
    ok("the inventory script holds no command that writes (no rm, mv, cp, git, mkdir, touch, tee) and no redirect to a file (found: %s %s)" % (writers, redirects),
       writers == [] and redirects == [])
    acode = "\n".join(re.sub(r"(^|\s{2,})#.*$", "", line) for line in s.splitlines())
    ok("the same search does find the writers in the apply script (the search can fail)", {"rm", "mv", "git"} <= set(
        re.findall(r"(?:^|[;&|({]|\bthen|\bdo|\belse|\$\()\s*(?:timeout \S+ |\"\$\{IDLE\[@\]\}\" )*(rm|mv|cp|ln|git|mkdir|rmdir|touch|tee|chmod|truncate|dd|install|sed -i)\b", acode, re.M)))
    dele = [x.strip() for x in acode.splitlines() if re.search(r"(^|[\s(;])rm -rf |worktree remove --force|xargs .* rm ", x) and "P_KIND" not in x]
    ok("every delete command in the apply script is written under the idle prefix \"${IDLE[@]}\" (%d commands: rm, git worktree remove, the temp batch)" % len(dele),
       len(dele) >= 6 and all('"${IDLE[@]}" rm -rf' in x or '"${IDLE[@]}" git ' in x or '"${IDLE[@]}" xargs ' in x for x in dele))
    ok("the idle prefix is ionice -c3 nice -n19 (nice alone only where ionice is missing)", "IDLE=(nice -n19); command -v ionice >/dev/null 2>&1 && IDLE=(ionice -c3 nice -n19)" in s)
    for bad in ("../x", "a b", "", "abc", "A"):
        try:
            J.row_check_script(c, bad, 1)
            ok("row-check refuses the slot name %r" % bad, False)
        except ValueError:
            ok("row-check refuses the slot name %r" % bad, True)
    try:
        J.inventory_script(cfg(host_root="/home/builder; rm -rf /"))
        ok("a host root that is not a plain path is refused", False)
    except ValueError:
        ok("a host root that is not a plain path is refused", True)


# ---------------------------------------------------------------- (A) the units come back after a reboot by themselves
def unit(path):
    sec, out = None, {}
    for line in open(path).read().splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            sec = line[1:-1]
        elif line and not line.startswith("#") and "=" in line and sec:
            k, v = line.split("=", 1)
            out.setdefault(sec, {}).setdefault(k.strip(), []).append(v.strip())
    return out


def t_units_come_back_after_a_reboot():
    ud = os.path.join(HERE, "..", "units")
    tp, sp = os.path.join(ud, "train-disk-janitor.timer"), os.path.join(ud, "train-disk-janitor.service")
    ok("both unit files are in train/units", os.path.isfile(tp) and os.path.isfile(sp))
    if not (os.path.isfile(tp) and os.path.isfile(sp)):
        return
    t, s = unit(tp), unit(sp)
    ok("the timer is wanted by timers.target (enabled once, it starts at every boot of the user manager)", t.get("Install", {}).get("WantedBy") == ["timers.target"])
    ok("the timer is Persistent=true (a run missed while the box was down is made up at start)", t.get("Timer", {}).get("Persistent") == ["true"])
    cal = t.get("Timer", {}).get("OnCalendar", [""])[0]
    ok("the timer fires every 10 minutes on the wall clock (Persistent needs OnCalendar)", cal.startswith("*:") and cal.endswith("/10"))
    ok("the timer starts the janitor's service", t.get("Timer", {}).get("Unit") == ["train-disk-janitor.service"])
    ok("the service is a oneshot", s.get("Service", {}).get("Type") == ["oneshot"])
    ex = s.get("Service", {}).get("ExecStart", [""])
    ok("the service runs disk_janitor.py --apply from the installed checkout, and nothing else",
       len(ex) == 1 and ex[0].endswith("%h/src/build-train/train/bin/disk_janitor.py --apply") and "python3" in ex[0])
    ok("the service has no [Install] section and no Restart= (the timer is what starts it again)", "Install" not in s and "Restart" not in s.get("Service", {}))
    ok("the service reaches the hosts through the shared build agent, as the other v3 units do",
       "SSH_AUTH_SOCK=%t/nostromo-build.agent" in s.get("Service", {}).get("Environment", []))
    limit = s.get("Service", {}).get("TimeoutStartSec", ["0"])[0]
    ok("the service's time limit covers one inventory plus one apply", limit.isdigit() and int(limit) >= J.DEFAULTS["inventory_timeout_s"] + J.DEFAULTS["apply_timeout_s"])
    doc = open(os.path.join(HERE, "..", "..", "docs", "DISK-JANITOR.md")).read() if os.path.isfile(os.path.join(HERE, "..", "..", "docs", "DISK-JANITOR.md")) else ""
    ok("the install step in docs/DISK-JANITOR.md enables the TIMER and checks linger",
       "systemctl --user enable --now train-disk-janitor.timer" in doc and "loginctl show-user" in doc and "Linger" in doc)
    ok("the docs say the old loop must be stopped first (never two cleaners)", "l6-reclaim-loop" in doc and "never two cleaners" in doc.lower())


# ---------------------------------------------------------------- the host scripts against a real tree
def git(*a, cwd=None):
    r = subprocess.run([REAL_GIT] + list(a), cwd=cwd, capture_output=True, text=True,
                       env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                                GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null"))
    if r.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(a), r.stderr))
    return r.stdout.strip()


def age(path, seconds):
    """Set the modification time of a path and of everything in it (bottom up) to `seconds` ago."""
    t = time.time() - seconds
    for d, dirs, files in os.walk(path, topdown=False):
        for n in files + dirs:
            p = os.path.join(d, n)
            if not os.path.islink(p):
                os.utime(p, (t, t))
    os.utime(path, (t, t))


def fill(path, kb=64, fingerprint=True):
    os.makedirs(os.path.join(path, "debug", "deps"), exist_ok=True)
    if fingerprint:
        os.makedirs(os.path.join(path, "debug", ".fingerprint", "crate-0123"), exist_ok=True)
    with open(os.path.join(path, "debug", "deps", "lib.rlib"), "wb") as f:
        f.write(b"x" * 1024 * kb)


def clone(path):
    os.makedirs(path)
    git("init", "-q", "-b", "main", cwd=path)
    open(os.path.join(path, "f.txt"), "w").write("x\n")
    git("add", "f.txt", cwd=path)
    git("commit", "-q", "-m", "one", cwd=path)
    return git("rev-parse", "HEAD", cwd=path)


def hold(cwd=None, env=None, note=None, py=None):
    """A real background process: with a cwd, a CARGO_TARGET_DIR or a command line that names a path. One process, in
    its own session, with no pipe of this test's: stop() ends exactly it and nothing is left behind."""
    cmd = [sys.executable, "-c", py] if py else [sys.executable, "-c", "import time; time.sleep(600)", note] if note else ["sleep", "600"]
    p = subprocess.Popen(cmd, cwd=cwd or "/", env=dict(os.environ, **(env or {})), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    procs.append(p)
    return p


def hold_file(path):
    """A real process with a file OPEN (its cwd is /, and its command line and environment name no path to the entry
    beyond one variable of its own)."""
    return hold(env={"JT_F": path}, py="import os, time; f = open(os.environ['JT_F']); time.sleep(600)")


def hold_socket(path):
    """A real process with a unix socket BOUND at path."""
    p = hold(env={"JT_F": path}, py="import os, socket, time; s = socket.socket(socket.AF_UNIX); s.bind(os.environ['JT_F']); s.listen(1); time.sleep(600)")
    for _ in range(100):
        if os.path.exists(path):
            break
        time.sleep(0.05)
    return p


def stop(p):
    p.kill()            # its own child, by the pid Popen returned; it has no children of its own
    p.wait()
    if p in procs:
        procs.remove(p)


def build(live_procs=True):
    """A stand-in for /home/demo -> (root, P: the named paths, [the background processes])."""
    base = tempfile.mkdtemp(prefix="host-", dir=TMP)
    root = os.path.join(base, "home", "builder")
    os.makedirs(os.path.join(root, "locks"))
    P, mine = {}, []
    old_t = int(time.time()) - 8 * 3600

    def slot_dir(x, lock=""):
        d = os.path.join(root, "review_lane-" + x)
        sha = clone(os.path.join(d, "remote-clone"))
        os.makedirs(os.path.join(d, "remote-wt"))
        for t in ("remote-target-l6", "remote-target-guest"):
            fill(os.path.join(d, t))
            open(os.path.join(d, t + ".buildlock"), "w").close()
        if lock is not None:
            open(os.path.join(root, "locks", "BUILD-VM-IN-USE-%s.lock" % x.upper()), "w").write(lock)
        return d, sha

    def wt(d, name, seconds=None):
        p = os.path.join(d, "remote-wt", name)
        git("worktree", "add", "-q", "--detach", p, "HEAD", cwd=os.path.join(d, "remote-clone"))
        if seconds is not None:
            age(p, seconds)
        return p

    # slot a: idle. Its l6 target is the least recently used on the host, its guest target the next.
    a, sha = slot_dir("a")
    P["a_l6"], P["a_guest"] = os.path.join(a, "remote-target-l6"), os.path.join(a, "remote-target-guest")
    age(P["a_l6"], 9 * 86400)
    age(P["a_guest"], 8 * 86400)
    P["a_orphan"] = wt(a, "%s-%d" % (sha, old_t), 8 * 3600)                      # an orphan row worktree
    P["a_young"] = wt(a, "%s-%d" % (sha[::-1], int(time.time()) - 600), 600)     # a row worktree 10 minutes old
    P["a_kept"] = wt(a, "kept-5643b53b", 30 * 86400)                             # a kept worktree, a month old
    for suffix in (".built", ".lock"):
        open(P["a_kept"] + suffix, "w").close()
    P["a_cut"] = wt(a, "cut-39-tree", 30 * 86400)                                # any other name: never removed
    P["a_notgit"] = os.path.join(a, "remote-wt", "%s-%d" % ("f" * 40, old_t))    # row-named, old, but git does not know it
    os.makedirs(P["a_notgit"])
    open(os.path.join(P["a_notgit"], "file"), "w").write("x")
    age(P["a_notgit"], 8 * 3600)
    P["a_leftover"] = os.path.join(a, "remote-target-l6.reclaim-20261211T101500Z")
    fill(P["a_leftover"])
    P["a_clone"] = os.path.join(a, "remote-clone")
    # slot b: its lock has a HOLDER. Everything in it looks old.
    b, sha = slot_dir("b", 'HOLDER {"id":"row-1","since_utc":"2026-12-12T10:00:00Z"}\nWAITING {"id":"row-2"}\n')
    P["b_l6"], P["b_guest"] = os.path.join(b, "remote-target-l6"), os.path.join(b, "remote-target-guest")
    age(P["b_l6"], 20 * 86400)
    age(P["b_guest"], 20 * 86400)
    P["b_wt"] = wt(b, "%s-%d" % (sha, old_t), 8 * 3600)
    P["b_leftover"] = os.path.join(b, "remote-target-l6.reclaim-20261211T101500Z")   # a leftover inside the busy slot
    fill(P["b_leftover"])
    # slot c: idle lock, but a real process has its cwd inside the slot's worktree (a running row)
    c, sha = slot_dir("c")
    P["c_l6"], P["c_guest"] = os.path.join(c, "remote-target-l6"), os.path.join(c, "remote-target-guest")
    age(P["c_l6"], 20 * 86400)
    P["c_wt"] = wt(c, "%s-%d" % (sha, old_t), 8 * 3600)
    # slot d: idle lock, but a real process has CARGO_TARGET_DIR on its target (the in-use target)
    d, _ = slot_dir("d")
    P["d_l6"], P["d_guest"] = os.path.join(d, "remote-target-l6"), os.path.join(d, "remote-target-guest")
    age(P["d_l6"], 20 * 86400)
    # slot e: idle lock, no process, but the store has a queued row on it
    e, _ = slot_dir("e")
    P["e_l6"] = os.path.join(e, "remote-target-l6")
    age(P["e_l6"], 20 * 86400)
    # slot f: idle, used a minute ago (the warmest)
    f, _ = slot_dir("f")
    P["f_l6"], P["f_guest"] = os.path.join(f, "remote-target-l6"), os.path.join(f, "remote-target-guest")
    age(P["f_l6"], 7200)
    age(P["f_guest"], 3600)
    # slot g: idle lock, but a real process names its folder on its command line
    g, _ = slot_dir("g")
    P["g_l6"] = os.path.join(g, "remote-target-l6")
    age(P["g_l6"], 20 * 86400)
    # the shared clone (never list) with a worktree in an old, unowned family
    sd = os.path.join(root, "sample_project")
    clone(sd)
    P["sample_project"] = sd
    P["stale_allowed"] = os.path.join(root, "nostromo-l3-x")                         # stale, unreferenced, in the allow file
    os.makedirs(P["stale_allowed"])
    fill(os.path.join(P["stale_allowed"], "remote-target-l6"))
    P["stale_allowed_wt"] = os.path.join(P["stale_allowed"], "remote-wt", "w1")
    os.makedirs(os.path.dirname(P["stale_allowed_wt"]))
    git("worktree", "add", "-q", "--detach", P["stale_allowed_wt"], "HEAD", cwd=sd)
    age(P["stale_allowed"], 30 * 86400)
    for key, name, days in (("stale_listed", "ucheck-6ee02e1027b3", 30),      # stale, unreferenced, NOT in the allow file
                            ("referenced", "nostromo-l2-y", 30),              # old, but a live script names it
                            ("templated", "train-z", 30),                     # old; no script names it, one builds names of its shape
                            ("in_use", "nostromo-l4-w", 30),                  # old and unreferenced, but a process sits in it
                            ("fresh", "ucheck-1575f2f76d19", 1),              # unreferenced, written a day ago
                            ("held", "l9-clean-tgt-int", 30),                 # old, unreferenced, named in a HOLD file
                            ("protected", "l9-clean-tgt-main", 30)):          # old, unreferenced, in the protect file AND the allow file
        P[key] = os.path.join(root, name)
        fill(os.path.join(P[key], "target"), fingerprint=False)
        age(P[key], days * 86400)
    P["logs"] = os.path.join(root, "review_lane", "detached")
    os.makedirs(P["logs"])
    open(os.path.join(P["logs"], "cover1-aaaaaaaa-a.log"), "w").write("REMOTE-RUN START\n")
    age(os.path.join(root, "review_lane"), 60 * 86400)
    P["top_leftover"] = os.path.join(root, "nostromo-l1-q.reclaim-20261210T000000Z")
    fill(P["top_leftover"])

    # offload keys: ~/offload/<key>/{wt,target,tmp,out}, wt a worktree of ~/sample_project (offload.sh)
    off = os.path.join(root, "offload")

    def key(name, hours, git_wt=True):
        k = os.path.join(off, name)
        for sub in ("target", "tmp", "out"):
            os.makedirs(os.path.join(k, sub))
        fill(os.path.join(k, "target"))
        if git_wt:
            git("worktree", "add", "-q", "--detach", os.path.join(k, "wt"), "HEAD", cwd=sd)
        else:
            os.makedirs(os.path.join(k, "wt"))
            open(os.path.join(k, "wt", "f.txt"), "w").write("x\n")
        age(k, hours * 3600)
        return k

    P["off_dead"] = key("l3-wt15000-95d12cf8", 72)                 # dead: goes, its wt through git on ~/sample_project
    P["off_dead_plain"] = key("l4-plain-11112222", 120, git_wt=False)   # dead, its wt not a git worktree: plain removal
    P["off_cwd"] = key("l1-busy-33334444", 72)                     # a process has its cwd in the key's wt
    P["off_env"] = key("l2-env-55556666", 72)                      # a process has CARGO_TARGET_DIR on the key's target
    P["off_cmd"] = key("l5-rsync-77778888", 72)                    # a command line names it as offload/<key>/wt/ (rsync's server side)
    P["off_young"] = key("l3-young-9999aaaa", 12)                  # written 12 h ago
    P["off_locked"] = key("l3-locked-bbbbcccc", 72)                # an offload run holds the key's lock on the fleet box
    P["off_protected"] = key("l2-keep-ddddeeee", 72)               # in the protect file
    P["off_leftover"] = os.path.join(off, "l9-old-ffff0000.reclaim-20261212T000000Z")
    fill(P["off_leftover"])

    # check-arm worktrees: ~/gatearm/wt-<PR>-par, each a worktree of ~/sample_project; and a cargo target beside them
    ga = os.path.join(root, "gatearm")
    os.makedirs(ga)

    def armwt(name, hours, git_wt=True):
        w = os.path.join(ga, name)
        if git_wt:
            git("worktree", "add", "-q", "--detach", w, "HEAD", cwd=sd)
            os.makedirs(os.path.join(w, "backend"))
            open(os.path.join(w, "backend", "x.rs"), "w").write("fn main() {}\n")
        else:
            os.makedirs(w)
            open(os.path.join(w, "f.txt"), "w").write("x\n")
        age(w, hours * 3600)
        return w

    P["arm_dead"] = armwt("wt-15000-par", 72)                   # dead: goes through git on ~/sample_project
    P["arm_cwd"] = armwt("wt-15001-par", 72)                    # a process has its cwd inside
    P["arm_open"] = armwt("wt-15003-par", 72)                   # a process holds a file open inside
    P["arm_young"] = armwt("wt-15002-par", 12)                  # written 12 h ago
    P["arm_unit"] = armwt("wt-15954-par", 72)                   # an arm unit for PR 85954 is active on the fleet box
    P["arm_marker"] = armwt("wt-16323-par", 72)                 # PR 86323 was armed a minute ago (rr/guest-state/armed-16323-*)
    P["arm_named"] = armwt("wt-l9-embedwarm", 30 * 24)          # a live script names it outright
    P["arm_plain"] = armwt("wt-15005-par", 72, git_wt=False)    # git does not know it: left for a hand look
    P["arm_protected"] = armwt("wt-15006-par", 72)              # in the protect file
    P["arm_target"] = os.path.join(ga, "target-sampleci-embed")     # a cargo target: the budget's, least recently used of all
    fill(P["arm_target"])
    age(P["arm_target"], 20 * 86400)
    P["arm_leftover"] = os.path.join(ga, "target-old.reclaim-20261212T000000Z")
    fill(P["arm_leftover"])

    # the temp folders
    tmpd, vtmp = os.path.join(base, "tmp"), os.path.join(base, "var", "tmp")
    os.makedirs(tmpd)
    os.makedirs(vtmp)

    def tent(d, name, hours, plain=False):
        p = os.path.join(d, name)
        if plain:
            open(p, "w").write("x" * 100)
        else:
            os.makedirs(os.path.join(p, "sub"))
            open(os.path.join(p, "sub", "data"), "w").write("x" * 100)
        age(p, hours * 3600) if not plain else os.utime(p, (time.time() - hours * 3600,) * 2)
        return p

    P["tmp_dead"] = tent(tmpd, "sample_project-test-builder-4242", 48)     # a 2-day-old test folder: goes
    P["tmp_dead2"] = tent(tmpd, "vkstage-17-3", 9 * 24)
    P["tmp_deadfile"] = tent(tmpd, "tmp.aB3dE9", 48, plain=True)
    P["vtmp_dead"] = tent(vtmp, "nextest-lanes.Qw12Er", 72)
    P["tmp_open"] = tent(tmpd, "sample_project-test-lane-7", 48)           # a process has a file OPEN under it
    P["tmp_cwd"] = tent(tmpd, "vkd-5", 48)                             # a process has its cwd under it
    P["tmp_sock"] = tent(tmpd, "ks-portal-sock", 48)                   # a process has a unix socket bound in it
    P["tmp_keep"] = tent(tmpd, "l6-rampg-fresh.1234", 30 * 24)         # on the keep list
    P["tmp_keep2"] = tent(tmpd, "l6cap.lock", 30 * 24, plain=True)     # on the keep list (a lock file)
    P["tmp_named"] = tent(tmpd, "test-lanes", 30 * 24)            # a live script names /tmp/test-lanes outright
    P["tmp_held"] = tent(vtmp, "check-chat-tests.held1", 30 * 24)      # a HOLD file names it
    P["tmp_protected"] = tent(tmpd, "fsl-gate.keepme", 5 * 24)         # the protect file names it
    P["tmp_young"] = tent(tmpd, "sample_project-test-builder-9999", 12)    # 12 h old
    P["tmp_odd"] = tent(tmpd, "odd name", 30 * 24)                     # a name with a space: never touched
    P["tmp_dot"] = tent(tmpd, ".hidden-cache", 30 * 24)                # a dot-entry: never touched
    P["tmp_built"] = tent(tmpd, "arm-scratch-77", 30 * 24)             # a live script BUILDS names of this start (/tmp/arm-scratch-$n)
    P["tmp_lock"] = tent(tmpd, "slot-7.lock", 30 * 24, plain=True)     # a regular file with "lock" in its name: slot locks live for days
    P["tmp_fifo"] = os.path.join(tmpd, "old-pipe")                     # a fifo
    os.mkfifo(P["tmp_fifo"])
    P["tmp_sockfile"] = os.path.join(tmpd, "dead.sock")                # a socket nobody listens on any more
    import socket
    sk = socket.socket(socket.AF_UNIX)
    sk.bind(P["tmp_sockfile"])
    sk.close()
    for k in ("tmp_fifo", "tmp_sockfile"):
        os.utime(P[k], (time.time() - 30 * 86400,) * 2)
    P["tmpd"], P["vtmp"] = tmpd, vtmp
    if live_procs:
        mine.append(hold(cwd=P["c_wt"]))
        mine.append(hold(env={"CARGO_TARGET_DIR": P["d_l6"]}))
        mine.append(hold(note=os.path.join(g, "remote-wt") + "/x"))
        mine.append(hold(cwd=os.path.join(P["in_use"], "target")))
        mine.append(hold(cwd=os.path.join(P["off_cwd"], "wt")))
        mine.append(hold(env={"CARGO_TARGET_DIR": os.path.join(P["off_env"], "target")}))
        mine.append(hold(note="offload/l5-rsync-77778888/wt/"))
        mine.append(hold_file(os.path.join(P["tmp_open"], "sub", "data")))
        mine.append(hold(cwd=os.path.join(P["tmp_cwd"], "sub")))
        mine.append(hold_file(os.path.join(f, "remote-clone", "f.txt")))     # a file held OPEN inside idle slot f: not a row
        mine.append(hold(cwd=os.path.join(P["arm_cwd"], "backend")))
        mine.append(hold_file(os.path.join(P["arm_open"], "backend", "x.rs")))
        mine.append(hold_socket(os.path.join(P["tmp_sock"], "s.sock")))
        os.utime(P["tmp_sock"], (time.time() - 48 * 3600,) * 2)          # binding the socket touched the folder: make it old again
        time.sleep(0.4)
    return root, P, mine


LIVE = ("b_l6", "b_guest", "b_wt", "c_l6", "c_guest", "c_wt", "d_l6", "d_guest", "e_l6", "g_l6",
        "off_cwd", "off_env", "off_cmd", "arm_cwd", "arm_open", "tmp_open", "tmp_cwd", "tmp_sock")
NEVER = ("a_kept", "a_cut", "a_young", "a_notgit", "a_clone", "sample_project", "logs", "stale_listed", "referenced", "templated",
         "in_use", "fresh", "held", "protected", "off_young", "off_locked", "off_protected",
         "tmp_keep", "tmp_keep2", "tmp_named", "tmp_held", "tmp_protected", "tmp_young", "tmp_odd", "tmp_dot",
         "tmp_built", "tmp_lock", "tmp_fifo", "tmp_sockfile",
         "arm_young", "arm_unit", "arm_marker", "arm_named", "arm_plain", "arm_protected")
GO = ("arm_leftover", "a_leftover", "b_leftover", "top_leftover", "off_leftover", "off_dead_plain", "off_dead", "arm_dead", "a_orphan", "stale_allowed",
      "arm_target", "a_l6", "a_guest", "f_l6", "f_guest", "tmp_dead", "tmp_dead2", "tmp_deadfile", "vtmp_dead")
GO3 = ("arm_leftover", "top_leftover", "a_leftover", "b_leftover", "off_leftover", "off_dead_plain", "off_dead", "arm_dead")   # the shipped three scopes, in order
N_GO = 17        # actions: 5 leftovers, 2 offload keys, 1 arm worktree, 1 row worktree, 1 family, 5 targets, 2 temp batches (4 entries)
FLEET_LOCKS = os.path.join(TMP, "fleet-tmp")
os.makedirs(FLEET_LOCKS)
fleet_held = []


def runner(host, script, timeout=90):
    """Stands in for trainlib.ssh_host: the script on stdin of `bash -s`, as rr/ssh-interim.sh runs it on the host."""
    r = subprocess.run(["bash", "-s"], input=script, capture_output=True, text=True, timeout=timeout,
                       env=dict(os.environ, PATH=os.path.join(TMP, "shim") + os.pathsep + os.environ["PATH"]))
    return r.returncode, r.stdout, r.stderr


def git_log():
    try:
        return open(GIT_LOG).read().splitlines()
    except OSError:
        return []


def setup(root, P, **kw):
    """The fleet-box side of one fixture: the config, the files of the state folder, the grep folder, the store."""
    for f in os.listdir(T.STATE):
        p = os.path.join(T.STATE, f)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for f in os.listdir(T.RR):
        fp = os.path.join(T.RR, f)
        shutil.rmtree(fp) if os.path.isdir(fp) else os.remove(fp)
    open(os.path.join(T.RR, "slota-q.sh"), "w").write(
        "export OWN=/home/builduser/nostromo-l2-y\nfor s in a b; do ls ~/train-$s; done\n"
        "export SAMPLECI_TEST_LANE_LOCK_ROOT=/tmp/test-lanes\nS=/tmp/arm-scratch-$n; ls ~/gatearm/wt-$n-par\ncd ~/gatearm/wt-l9-embedwarm\n")
    os.makedirs(os.path.join(T.RR, "guest-state"), exist_ok=True)
    open(os.path.join(T.RR, "guest-state", "armed-16323-b8f3a6a1"), "w").close()        # PR 86323 was armed just now
    open(os.path.join(T.RR, "slota-q.sh.bak-20261201"), "w").write("cd /home/builduser/ucheck-6ee02e1027b3\n")       # a backup copy names it: not a reference
    open(os.path.join(T.RR, "HOLD-15239.txt"), "w").write("lane 9 reads ~/l9-clean-tgt-int until the cut; keep /var/tmp/check-chat-tests.held1 too\n")
    open(os.path.join(T.RR, "slotpick-recent.txt"), "w").write("# note\na %d\nf %d\n" % (T.now() - 7200, T.now() - 3600))
    open(J.state_path("disk-janitor-allow.txt"), "w").write("# the owner confirmed these\nnostromo-l3-x\nl9-clean-tgt-main\n")
    open(J.state_path("disk-janitor-protect.txt"), "w").write("\n".join(P[k] for k in ("protected", "off_protected", "tmp_protected", "arm_protected")) + "\n")
    # offload.sh's own lock for one key is held "by a run" on the fleet box (this test process stands in for it)
    while fleet_held:
        fleet_held.pop().close()
    for f in os.listdir(FLEET_LOCKS):
        os.remove(os.path.join(FLEET_LOCKS, f))
    import fcntl
    h = open(os.path.join(FLEET_LOCKS, "offload-%s.lock" % os.path.basename(P["off_locked"])), "w")
    fcntl.flock(h, fcntl.LOCK_EX)
    fleet_held.append(h)
    c = T.db()
    c.execute("INSERT INTO hosts (host, reachable, updated_at) VALUES (?,1,?)", (HOST, T.now()))
    c.execute("INSERT INTO rows (tag, host, slot, sha8, state, kind, updated_at) VALUES ('cover15000-12345678-e', ?, 'e', '12345678', 'queued', 'cover', ?)", (HOST, T.now()))
    c.commit()
    # always over the line (a real disk cannot be filled to order): cleaning starts at 0% used and goes on to 0% used
    # other_cleaner_re is empty because this box may itself be running the old loop; the rule has its own test
    conf = cfg(host_root=root, start_used_pct=0, restore_used_pct=0, urgent_used_pct=100, load_max=10 ** 6, min_target_gb=0, other_cleaner_re="",
               tmp_dirs=P["tmpd"] + " " + P["vtmp"], offload_lock_fmt=os.path.join(FLEET_LOCKS, "offload-{key}.lock"), io_pressure_file=PSI)
    conf.update(kw)
    open(PSI, "w").write(PSI_LOW)             # no I/O pressure unless a test says so
    for x in (".clear", ".fast"):
        if os.path.exists(SLEEP_HOOK + x):
            os.remove(SLEEP_HOOK + x)
    open(SLEEP_LOG, "w").close()
    roots = [{"name": "rr", "dir": T.RR, "globs": ("*.sh", "*.py"), "recursive": False}]
    return conf, c, roots


class Args:
    verbose = False
    all_sizes = False
    json = False


def snapshot(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs.sort()
        for n in sorted(files + dirs):
            p = os.path.join(d, n)
            st = os.lstat(p)
            out.append((p[len(root):], st.st_size if os.path.isfile(p) else 0, int(st.st_mtime)))
    return out


def both_halves(P, expect_gone=GO):
    """The check with two halves. -> the list of what is wrong: a path that had to go and is still there, or a path that
    had to stay and is gone. An empty list is the pass."""
    wrong = ["still there: " + k for k in expect_gone if os.path.lexists(P[k])]
    wrong += ["GONE (live): " + k for k in LIVE if not os.path.lexists(P[k])]
    wrong += ["GONE (never): " + k for k in NEVER if not os.path.lexists(P[k])]
    return wrong


def apply_pass(conf, c, roots, runner_override=None):
    lines = []
    rec = J.one_pass(HOST, conf, "apply", conn=c, runner=runner_override or runner, args=Args, out=lines.append, roots=roots, rr=T.RR)
    c.commit()
    return rec, lines


def act_lines():
    """The log's lines of actions (a pass also writes its head and its IO-BRAKEs there)."""
    return [x for x in log_lines() if x.get("action")]


def log_lines():
    try:
        return [json.loads(x) for x in open(J.state_path("disk-janitor.jsonl")).read().splitlines()]
    except OSError:
        return []


J_other = J.other_cleaner_active
J.other_cleaner_active = lambda cfg: None       # this box may run the old loop; "never two cleaners" has its own test below
J_list_arm_units = J.list_arm_units
J.list_arm_units = lambda cfg: ["l6-aa-15954-2681169d.service"]      # the fleet box's arm units, as the fixture has them


def t_host_inventory_reads_the_tree():
    root, P, mine = build()
    conf, c, roots = setup(root, P)
    before = snapshot(root)
    open(GIT_LOG, "w").close()
    names, prefixes, whole = J.tmp_keep_names(conf, roots)
    names.add(os.path.basename(P["tmp_protected"]))
    rc, out, err = runner(HOST, J.inventory_script(conf, keep_names=(names, prefixes)))
    i = J.parse_inventory(out)
    ok("the inventory script ends 0 and its output is whole (host line, end line, every line JSON)", rc == 0 and i["complete"] and i["bad_lines"] == 0 and whole)
    ok("the inventory script prints nothing on stderr (no tool warning)", err == "")
    ok("the inventory script runs no git command at all", git_log() == [])
    ok("the inventory script writes nothing: the tree is the same, byte sizes and times, after it ran", snapshot(root) == before)
    ok("free and total bytes are read", isinstance(i["host"]["free"], int) and isinstance(i["host"]["total"], int) and i["host"]["free"] <= i["host"]["total"])
    s = i["slots"]
    ok("seven slots, each with both targets", len(s) == 7 and all(len(x["targets"]) == 2 for x in s.values()))
    ok("slot b's lock reads busy on both reads, with its HOLDER line", s["review_lane-b"]["lock1"] == "busy" and s["review_lane-b"]["lock2"] == "busy" and s["review_lane-b"]["lock_line"].startswith("HOLDER"))
    ok("slot a's lock reads idle on both reads", (s["review_lane-a"]["lock1"], s["review_lane-a"]["lock2"]) == ("idle", "idle"))
    ok("slot c: the process with its cwd in the worktree is found", s["review_lane-c"]["nproc"] == 1 and s["review_lane-c"]["procs"][0][1] == "cwd")
    ok("slot d: the process with CARGO_TARGET_DIR on the target is found", s["review_lane-d"]["nproc"] == 1 and s["review_lane-d"]["procs"][0][1] == "env")
    ok("slot g: the process naming the folder on its command line is found", s["review_lane-g"]["nproc"] == 1 and s["review_lane-g"]["procs"][0][1] == "cmd")
    ok("slots a, e and f: no process", [s["review_lane-" + x]["nproc"] for x in "aef"] == [0, 0, 0])
    wt = {w["name"]: w for w in s["review_lane-c"]["worktrees"]}
    ok("the worktree a process sits in says so", list(wt.values())[0]["nproc"] == 1)
    wa = {os.path.basename(w["path"]): w for w in s["review_lane-a"]["worktrees"]}
    ok("slot a's five worktree folders are listed; the kept one's .built and .lock files are not", len(wa) == 5 and "kept-5643b53b" in wa)
    ok("a real worktree names its parent clone; the folder git does not know has none",
       "/remote-clone/.git/worktrees/" in wa[os.path.basename(P["a_orphan"])]["gitdir"] and wa[os.path.basename(P["a_notgit"])]["gitdir"] == "")
    ta = {t["name"]: t for t in s["review_lane-a"]["targets"]}
    ok("a target's use time is read from its top level and its .fingerprint folder",
       abs(ta["remote-target-l6"]["fp_mtime"] - (time.time() - 9 * 86400)) < 120 and abs(J.last_used(ta["remote-target-l6"]) - (time.time() - 9 * 86400)) < 120)
    ok("targets of idle slots are measured (du); targets of slots in use are NOT", all(t["bytes"] and t["bytes"] > 60000 for t in ta.values())
       and all(t["bytes"] is None for x in "bcdg" for t in s["review_lane-" + x]["targets"]))
    ok("the five leftovers are found: top level, inside slots (the busy slot's too), inside the offload folder and inside the arm folder",
       sorted(r["path"] for r in i["reclaim"]) == sorted(P[k] for k in ("a_leftover", "b_leftover", "top_leftover", "off_leftover", "arm_leftover")))
    ce = {e["name"]: e for e in i["centries"]}
    ok("the arm folder's ten entries are listed: nine worktrees and one cargo target (the leftover is neither)", len(ce) == 10 and sorted(e["kind"] for e in ce.values()) == ["target"] + ["wt"] * 9)
    ok("an arm worktree names its clone; the plain folder does not", "/sample_project/.git/worktrees/" in ce["wt-15000-par"]["gitdir"] and ce["wt-15005-par"]["gitdir"] == "")
    ok("the arm worktree a process sits in and the one with a file held OPEN inside each say so (cwd, fd)",
       ce["wt-15001-par"]["nproc"] >= 1 and ce["wt-15001-par"]["procs"][0][1] == "cwd" and ce["wt-15003-par"]["nproc"] == 1 and ce["wt-15003-par"]["procs"][0][1] == "fd")
    ok("dead arm worktrees are measured; one in use and a young one are not", ce["wt-15000-par"]["bytes"] and ce["wt-15001-par"]["bytes"] is None and ce["wt-15002-par"]["bytes"] is None)
    ok("an open file does not make a SLOT busy (its lock and its processes are its test): slot f, with a file held open in its clone, still reads idle with no process",
       s["review_lane-f"]["nproc"] == 0 and (s["review_lane-f"]["lock1"], s["review_lane-f"]["lock2"]) == ("idle", "idle") and all(t["bytes"] for t in s["review_lane-f"]["targets"]))
    ok("each slot's lock time and its kept trees' .built time are read (the budget's order)", abs(s["review_lane-a"]["lock_mtime"] - time.time()) < 300 and s["review_lane-a"]["built"] > 0 and s["review_lane-b"]["built"] == 0)
    ok("kept worktrees of idle slots are measured in dry mode, as their own family", J.kept_worktrees(i)["count"] == 1 and J.kept_worktrees(i)["measured"] == 1 and J.kept_worktrees(i)["bytes"] > 0)
    ko = {o["key"]: o for o in i["offload"]}
    ok("eight offload keys are listed (the leftover is not a key), each with the newest time of its top level", len(ko) == 8
       and abs(ko["l3-wt15000-95d12cf8"]["newest"] - (time.time() - 72 * 3600)) < 120 and abs(ko["l3-young-9999aaaa"]["newest"] - (time.time() - 12 * 3600)) < 120)
    ok("the key a process sits in, the key a CARGO_TARGET_DIR names and the key a command line names as offload/<key>/ (no home folder in it) each say so",
       [ko[k]["nproc"] for k in ("l1-busy-33334444", "l2-env-55556666", "l5-rsync-77778888")] == [1, 1, 1]
       and [ko[k]["procs"][0][1] for k in ("l1-busy-33334444", "l2-env-55556666", "l5-rsync-77778888")] == ["cwd", "env", "cmd"])
    ok("a key's wt that is a git worktree names its clone; a plain folder does not", "/sample_project/.git/worktrees/" in ko["l3-wt15000-95d12cf8"]["wt_gitdir"] and ko["l4-plain-11112222"]["wt_gitdir"] == "")
    ok("dead keys are measured; a key in use and a young key are not", ko["l3-wt15000-95d12cf8"]["bytes"] and ko["l1-busy-33334444"]["bytes"] is None and ko["l3-young-9999aaaa"]["bytes"] is None)
    tm = {t["dir"]: t for t in i["tmp"]}
    ok("the temp folder: 3 dead entries, 3 in use (an open file, a cwd, a bound socket), 4 kept by name (one on the keep list, one a live script names, one whose start a live script builds, one the protect file names), 4 sockets, fifos and lock files, 2 left alone for their names (a space, a leading dot); the young one is none of these",
       (tm[P["tmpd"]]["removable"], tm[P["tmpd"]]["in_use"], tm[P["tmpd"]]["kept_by_name"], tm[P["tmpd"]]["special"], tm[P["tmpd"]]["odd_names"]) == (3, 3, 4, 4, 2))
    ok("its oldest dead entries, oldest first, and their name shapes", tm[P["tmpd"]]["oldest"][0] == "vkstage-17-3" and sorted(tm[P["tmpd"]]["oldest"][1:]) == ["sample_project-test-builder-4242", "tmp.aB3dE9"]
       and ["vkstage-N-N", 1] in tm[P["tmpd"]]["families"] and ["tmp.*", 1] in tm[P["tmpd"]]["families"])
    ok("/var/tmp is read too: 1 dead entry, 1 kept because a HOLD file names it", (tm[P["vtmp"]]["removable"], tm[P["vtmp"]]["kept_by_name"]) == (1, 1))
    ok("dry mode measures the dead entries of the next batch and gives the largest first (only dead entries: none in use, kept or young)",
       tm[P["tmpd"]]["measured"] == 3 and sorted(x[1] for x in tm[P["tmpd"]]["top"]) == ["sample_project-test-builder-4242", "tmp.aB3dE9", "vkstage-17-3"]
       and [x[0] for x in tm[P["tmpd"]]["top"]] == sorted((x[0] for x in tm[P["tmpd"]]["top"]), reverse=True) and tm[P["tmpd"]]["measured_bytes"] == sum(x[0] for x in tm[P["tmpd"]]["top"]))
    rc3, out3, _ = runner(HOST, J.inventory_script(conf, size_families=[], keep_names=(names, prefixes)))
    ok("an apply pass's inventory does not measure temp entries at all", "measured" not in J.parse_inventory(out3)["tmp"][0])
    rc2, out2, _ = runner(HOST, J.inventory_script(conf))
    ok("without the list of names live scripts use, the inventory does not look at the temp folders at all", J.parse_inventory(out2)["complete"] and J.parse_inventory(out2)["tmp"] == [])
    fam = {f["name"]: f for f in i["families"]}
    ok("a top-level folder with a process inside says so", fam["nostromo-l4-w"]["nproc"] == 1)
    ok("the offload folder and the arm folder are not walked as families (their entries are read one by one)", fam["offload"]["newest"] is None and fam["gatearm"]["newest"] is None
       and isinstance(fam["sample_project"]["newest"], int))
    ok("a family's newest file time is read to depth 3", abs(fam["ucheck-1575f2f76d19"]["newest"] - (time.time() - 86400)) < 120 and abs(fam["nostromo-l3-x"]["newest"] - (time.time() - 30 * 86400)) < 120)
    ok("stale families are measured; the fresh one and the one in use are not", fam["ucheck-6ee02e1027b3"]["bytes"] and fam["ucheck-1575f2f76d19"]["bytes"] is None and fam["nostromo-l4-w"]["bytes"] is None)
    # the load ceiling: no du at all
    rc, out, err = runner(HOST, J.inventory_script(dict(conf, load_max=0)))
    i2 = J.parse_inventory(out)
    ok("at or over the load ceiling the inventory measures nothing and says why", i2["complete"] and all(t["bytes"] is None for x in i2["slots"].values() for t in x["targets"])
       and "ceiling" in i2["end"]["measure_stopped"])
    # a cut-short answer
    ok("an answer cut short (no end line) is not a complete inventory", J.parse_inventory("\n".join(out.splitlines()[:-1]))["complete"] is False)
    ok("a broken line makes the inventory incomplete", J.parse_inventory(out + '\n{"k":"target",\n')["complete"] is False)
    for p in mine:
        stop(p)
    c.close()


def t_dry_writes_nothing():
    root, P, mine = build()
    conf, c, roots = setup(root, P)
    c.close()
    ro = T.db(readonly=True)
    ro.execute("SELECT count(*) FROM rows").fetchone()       # SQLite's own -shm/-wal files exist from here on, as on the live box
    before, state_before = snapshot(root), snapshot(T.STATE)
    lines = []
    rec = J.one_pass(HOST, conf, "dry", conn=ro, runner=runner, args=Args, out=lines.append, roots=roots)
    text = "\n".join(lines)
    ok("the dry pass ends ok and says how many would go", rec["ok"] and rec["result"].startswith("dry: %d would go" % N_GO))
    ok("the dry pass changes nothing on the host: the whole tree is the same", snapshot(root) == before)
    ok("the dry pass writes nothing in the state folder either (no log line, no dead-man file, no event)", snapshot(T.STATE) == state_before)
    ok("the dry list names every path that would go, with a size (a temp batch with its count)", all(P[k] in text for k in GO if not k.startswith(("tmp_", "vtmp_")))
       and " GB  " + P["a_l6"] in text and " GB  " + P["off_dead"] in text and " GB  " + P["arm_dead"] in text and "3 entries  " + P["tmpd"] in text and "1 entries  " + P["vtmp"] in text)
    ok("the dry list shows each temp folder's count, what is in use and kept, the name shapes and the oldest names, and says why it has no size",
       "TEMP FOLDER %s: 3 dead entries" % P["tmpd"] in text and "3 in use by a process, 4 kept by name, 4 sockets, fifos and lock files" in text and "vkstage-N-N x1" in text
       and "the oldest: vkstage-17-3" in text and "not measured: nothing inside an entry is read" in text)
    ok("the dry list keeps the stale families apart, under NEEDS OWNER CONFIRMATION", text.index("NEEDS OWNER CONFIRMATION (2)") < text.index(P["stale_listed"]) and text.count(P["stale_listed"]) == 1)
    ok("the family whose shape a script builds is listed there with the script's line as a caveat", text.index("NEEDS OWNER CONFIRMATION (2)") < text.index(P["templated"])
       and "CAVEAT: %s:2 builds names of this shape" % os.path.join(T.RR, "slota-q.sh") in text)
    would = "\n".join(x for x in text.splitlines() if re.match(r"^\s+\d+ (delete|remove|clean)-", x)) + "\n"
    ok("the dry list names no live or never-touched path as going", would.count("\n") == N_GO and not any(P[k] + "\n" in would for k in LIVE + NEVER))
    i0 = J.parse_inventory(runner(HOST, J.inventory_script(conf))[1])["host"]
    ok("the head says the unit once: GB = 10^9 bytes, and what df -BG would show in GiB (rounded up, as df does)",
       text.count("units: GB = 10^9 bytes") == 1 and "df -BG shows GiB: " in text and " of %dG." % -(-i0["total"] // 2 ** 30) in text
       and J.gib(8519500000000) == "7935G" and J.gib(2 ** 30) == "1G" and J.gib(2 ** 30 + 1) == "2G" and J.gib(None) == "?")
    heads = [x.split(":")[0] for x in text.splitlines() if x.startswith("SCOPE ")]
    ok("the dry list has ONE list for each scope, in the order of a pass", heads == ["SCOPE " + x for x in J.SCOPES])
    ok("each scope's head line counts its own paths", "SCOPE reclaim: " in text and "WOULD ACT on 5 path(s)" in text and "SCOPE gatearm: " in text and "SCOPE budget: " in text)
    ok("the dry list says which arms are live and armed", "check arms live on the fleet box: PR 85954; armed in the last 600 s: 16323" in text)
    ok("kept worktrees are their own line: counted, never removed", "KEPT WORKTREES (their own family, never removed): 1 on 1 slot(s); 1 measured" in text)
    first = [n for n, x in enumerate(text.splitlines()) if "clean-tmp" in x][0]
    ok("the temp scope's list starts with the largest paths: TOP 3 BY SIZE comes before its actions", "TOP 3 BY SIZE in %s, of the 3 dead entries measured" % P["tmpd"] in text
       and [n for n, x in enumerate(text.splitlines()) if "BY SIZE in" in x][0] < first)
    ok("the dry list has a total over the scopes that are on, and the row share", "TOTAL over the scopes that are on: %d path(s)" % N_GO in text and "ROW SHARE" in text)

    class V(Args):
        verbose = True
    lines = []
    J.one_pass(HOST, conf, "dry", conn=ro, runner=runner, args=V, out=lines.append, roots=roots)
    text = "\n".join(lines)
    ok("--verbose says why each live path is left alone", P["b_l6"] + ": its slot is in use: the slot lock reads busy,busy" in text
       and P["c_l6"] + ": its slot is in use: 1 process(es) name the slot folder" in text
       and P["e_l6"] + ": its slot is in use: row cover15000-12345678-e is queued on this slot" in text)
    ok("--verbose says why each arm worktree that stays, stays", P["arm_cwd"] + ": 1 process(es) have it as cwd" in text and P["arm_young"] + ": written " in text
       and P["arm_unit"] + ": an arm unit for PR 85954 is active on the fleet box (l6-aa-15954-2681169d.service)" in text and P["arm_marker"] + ": PR 86323 was armed " in text
       and P["arm_named"] + ": named by a live script, " in text and P["arm_plain"] + ": git does not know it as a worktree" in text and P["arm_protected"] + ": the protect file names" in text)
    # the shipped policy: three scopes
    lines3 = []
    rec = J.one_pass(HOST, dict(conf, scopes=J.DEFAULTS["scopes"]), "dry", conn=ro, runner=runner, args=Args, out=lines3.append, roots=roots)
    text3 = "\n".join(lines3)
    would = [x.split("  ")[-1] for x in text3.splitlines() if re.match(r"^\s+\d+ (delete|remove|clean)-", x)]
    ok("with the shipped scopes the dry list is exactly the leftovers, the dead offload keys and the dead arm worktree, in that order",
       would == [P[k] for k in GO3] and rec["result"].startswith("dry: 8 would go") and [x.split(":")[0] for x in text3.splitlines() if x.startswith("SCOPE ")] == ["SCOPE reclaim", "SCOPE offload", "SCOPE gatearm"])
    ok("... it says which scopes are off and how much each left unplanned", "OFF: worktrees, owners, budget, tmp" in text3 and "(scope budget) is OFF: 5 path(s)" in text3 and "(scope owners) is OFF: 3 path(s)" in text3)
    ok("... and the host is not asked to look at the temp folders at all", "TEMP FOLDER" not in text3)
    ok("--verbose says why each offload key that stays, stays", P["off_cwd"] + ": 1 process(es) name the key" in text and P["off_young"] + ": written " in text
       and P["off_locked"] + ": an offload run of this key holds its lock on the fleet box" in text and P["off_protected"] + ": the protect file names" in text)
    ok("--verbose says why the referenced, held and protected families stay", "nostromo-l2-y: referenced by " + os.path.join(T.RR, "slota-q.sh") + ":1" in text
       and "l9-clean-tgt-int: HOLD file HOLD-15239.txt names l9-clean-tgt-int" in text and "l9-clean-tgt-main: the protect file names" in text)
    for p in mine:
        stop(p)
    ro.close()


def t_apply_both_halves():
    root, P, mine = build()
    conf, c, roots = setup(root, P)
    listed = git("worktree", "list", cwd=P["a_clone"])
    open(GIT_LOG, "w").close()
    open(PRIO_LOG, "w").close()
    rec, _ = apply_pass(conf, c, roots)
    gl = git_log()
    pr = [x.split(" ", 3) for x in open(PRIO_LOG).read().splitlines()]
    dels = [x for x in pr if (x[0] == "rm" and "-rf" in x[3]) or (x[0] == "git" and " worktree remove " in x[3])]
    ok("EVERY delete ran at idle I/O priority and niceness 19 (ionice -c3 nice -n19): %d rm and %d git worktree remove, read from the processes themselves" % (
        sum(1 for x in dels if x[0] == "rm"), sum(1 for x in dels if x[0] == "git")),
       len(dels) >= 17 and all(x[1] == "19" and x[2] == "idle" for x in dels) and sum(1 for x in dels if x[0] == "git") == 4)
    ok("the pass used no DISK-OVERRIDE (the load was under the ceiling) and says so by counting none", rec["overrides"] == 0 and "DISK-OVERRIDE" not in rec["result"])
    ok("PRINCIPLE 2: the orphan worktree is removed by `git worktree remove --force` on its parent clone, then `git worktree prune` there",
       "--git-dir=%s/.git worktree remove --force %s" % (P["a_clone"], P["a_orphan"]) in gl and "--git-dir=%s/.git worktree prune" % P["a_clone"] in gl)
    ok("PRINCIPLE 2: the stale family's worktree is removed by git on ITS parent clone, before the family is deleted",
       "--git-dir=%s/.git worktree remove --force %s" % (P["sample_project"], P["stale_allowed_wt"]) in gl and "--git-dir=%s/.git worktree prune" % P["sample_project"] in gl)
    ok("PRINCIPLE 2: a dead offload key's wt, a worktree of ~/sample_project, is removed by git there before the key is deleted",
       "--git-dir=%s/.git worktree remove --force %s/wt" % (P["sample_project"], P["off_dead"]) in gl)
    ok("PRINCIPLE 2: a dead arm worktree is removed by git on ~/sample_project", "--git-dir=%s/.git worktree remove --force %s" % (P["sample_project"], P["arm_dead"]) in gl)
    ok("git removed exactly those four worktrees and nothing else (the key whose wt is a plain folder needed no git)",
       sorted(x.split(" worktree remove --force ")[1] for x in gl if " worktree remove " in x) == sorted([P["a_orphan"], P["stale_allowed_wt"], P["off_dead"] + "/wt", P["arm_dead"]]))
    ok("ONE `git worktree prune` a clone a pass, after the removals (three removals on ~/sample_project, one prune)",
       sorted(x for x in gl if x.endswith(" worktree prune")) == sorted("--git-dir=%s/.git worktree prune" % P[k] for k in ("a_clone", "sample_project"))
       and [x for x in gl if " worktree " in x][-1].endswith(" worktree prune") and [x for x in gl if " worktree " in x][-2].endswith(" worktree prune"))
    left = git("worktree", "list", cwd=P["sample_project"])
    ok("~/sample_project no longer lists the dead key's wt and still lists the wt of every key that stayed", "l3-wt15000-95d12cf8" not in left
       and all(k in left for k in ("l1-busy-33334444", "l2-env-55556666", "l5-rsync-77778888", "l3-young-9999aaaa", "l3-locked-bbbbcccc", "l2-keep-ddddeeee"))
       and "wt-15000-par" not in left and all(k in left for k in ("wt-15001-par", "wt-15002-par", "wt-15003-par", "wt-15954-par", "wt-16323-par", "wt-l9-embedwarm", "wt-15006-par")))
    ok("the slot whose targets went keeps its kept worktree, with its .built and .lock files beside it", os.path.isdir(P["a_kept"]) and os.path.isfile(P["a_kept"] + ".built") and os.path.isfile(P["a_kept"] + ".lock"))
    wrong = both_halves(P)
    ok("BOTH HALVES: the leftovers, the orphan worktree, the allowed stale family and the idle slots' targets are gone; "
       "the live slot, the in-use target, kept-*, the held, the protected and the unconfirmed are all still there (wrong: %s)" % wrong, wrong == [])
    ok("the pass says what it did", rec["ok"] and rec["result"] == "applied: %d of %d planned action(s) acted" % (N_GO, N_GO) and rec["actions"] == N_GO and rec["tmp_removed"] == 4)
    after = git("worktree", "list", cwd=P["a_clone"])
    ok("the orphan worktree went through git: its parent clone no longer lists it, and still lists the kept and the young ones",
       os.path.basename(P["a_orphan"]) in listed and os.path.basename(P["a_orphan"]) not in after and "kept-5643b53b" in after and os.path.basename(P["a_young"]) in after)
    ok("the stale family's worktree went through git on ITS parent clone (the shared clone no longer lists it)", "nostromo-l3-x" not in git("worktree", "list", cwd=P["sample_project"]))
    ok("no half-deleted folder is left behind", not [n for d, dirs, _ in os.walk(root) for n in dirs if ".reclaim-" in n])
    ok("the slot keeps its clone, its build-lock files and its remote-wt folder", os.path.isdir(P["a_clone"]) and os.path.isfile(P["a_l6"] + ".buildlock") and os.path.isdir(os.path.dirname(P["a_orphan"])))
    ok("the row-named folder git does not know is left where it is (never rm), and was never planned", os.path.isfile(os.path.join(P["a_notgit"], "file")))
    L = act_lines()
    ok("the log starts with the pass's own head line, then one line an action", log_lines()[0].get("pass") == "start" and log_lines()[0]["planned"] == N_GO and len(log_lines()) == N_GO + 1)
    ok("one JSON line per action, in the planned order: leftovers first, then the offload keys oldest first, the worktree, the family, "
       "the targets least recently used first, the temp batches last",
       [x["action"] for x in L] == ["delete-leftover"] * 5 + ["remove-offload"] * 2 + ["remove-gatearm", "remove-worktree", "remove-family"] + ["clean-target"] * 5 + ["clean-tmp"] * 2
       and [x["path"] for x in L[5:7]] == [P["off_dead_plain"], P["off_dead"]] and L[7]["path"] == P["arm_dead"]
       and [x["path"] for x in L[10:15]] == [P["arm_target"], P["a_l6"], P["a_guest"], P["f_l6"], P["f_guest"]])
    ok("each line has the path, the bytes, the reason, the liveness evidence of the plan and of the host, the result and a UTC time",
       all(x["path"] and isinstance(x["bytes"], int) and x["bytes"] > 0 and x["reason"] and x["evidence"]["plan"] and x["evidence"]["host"]
           and x["result"] in ("deleted", "removed") and x["ts"].endswith("Z") and len(x["ts"]) == 20 for x in L[:15]))
    ok("a target's line carries the lock read twice, the process count and the build lock, as read on the host just before",
       L[11]["evidence"]["host"] == {"lock": "idle,idle", "procs": 0, "buildlock": "free"} and L[11]["evidence"]["plan"]["lock"] == "idle,idle")
    ok("an offload key's line says no process named it, when it was last written and how its wt went",
       L[6]["evidence"]["host"]["procs"] == 0 and L[6]["evidence"]["host"]["wt"].startswith("git worktree of ") and L[5]["evidence"]["host"]["wt"] == "not a git worktree")
    ok("an arm worktree's line says no process was inside, its PR and its clone, as planned and as read on the host",
       L[7]["evidence"]["plan"]["pr"] == 15000 and L[7]["evidence"]["host"]["procs"] == 0 and L[7]["evidence"]["host"]["clone"] == P["sample_project"] + "/.git" and L[7]["result"] == "removed")
    ok("a temp batch's line has the count (no bytes: nothing inside an entry is read) and how many entries were in use",
       [(x["path"], x["count"], x["bytes"], x["result"]) for x in L[15:]] == [(P["tmpd"], 3, None, "deleted"), (P["vtmp"], 1, None, "deleted")] and L[15]["evidence"]["host"]["in_use_entries"] == 3)
    removed = open(J.state_path("disk-janitor-tmp-removed.log")).read().splitlines()
    ok("every temp entry removed is written down by name, with host and UTC time", sorted(x.split()[2] for x in removed) == sorted(P[k] for k in ("tmp_dead", "tmp_dead2", "tmp_deadfile", "vtmp_dead"))
       and all(x.split()[1] == HOST and x.split()[0].endswith("Z") for x in removed))
    ok("the janitor took the offload lock of each key it removed and gave it back; it never took the lock a run holds",
       sorted(os.listdir(FLEET_LOCKS)) == sorted("offload-%s.lock" % os.path.basename(P[k]) for k in ("off_dead", "off_dead_plain", "off_locked"))
       and J.offload_locked([os.path.basename(P[k]) for k in ("off_dead", "off_dead_plain", "off_locked")], conf) == {os.path.basename(P["off_locked"])})
    ev = [json.loads(r[0]) for r in c.execute("SELECT data FROM events WHERE kind='janitor.act'")]
    ok("each action is also an event in the store", len(ev) == N_GO)
    sent = open(J.state_path("disk-janitor-last-apply.sh")).read()
    ok("the exact script sent is kept beside the log", sent.count("\ttarget\t") == 0 and sent.count("target\t" + root) == 5 and sent.count("cwt\t" + root) == 1)
    # the second pass: nothing left to do
    rec2, _ = apply_pass(conf, c, roots)
    ok("a second pass finds nothing to do and removes nothing more", rec2["ok"] and rec2["result"] == "nothing to do" and both_halves(P) == [] and len(act_lines()) == N_GO)
    # the row ends: the slot that was live is now cleaned
    for p in mine:
        stop(p)
    rec3, _ = apply_pass(conf, c, roots)
    ok("when the rows end, their slots' targets become the budget's (c, d and g go; b with a HOLDER and e with a queued row still stay)",
       not any(os.path.exists(P[k]) for k in ("c_l6", "c_guest", "d_l6", "d_guest", "g_l6")) and all(os.path.isdir(P[k]) for k in ("b_l6", "b_guest", "b_wt", "e_l6")))
    ok("and the orphan worktree of the slot that was live goes through git too", not os.path.exists(P["c_wt"]))
    ok("and the offload keys and temp entries their processes held go too; the young, the locked, the protected and the kept still stay",
       not any(os.path.lexists(P[k]) for k in ("off_cwd", "off_env", "off_cmd", "arm_cwd", "arm_open", "tmp_open", "tmp_cwd", "tmp_sock"))
       and all(os.path.lexists(P[k]) for k in ("off_young", "off_locked", "off_protected", "tmp_keep", "tmp_keep2", "tmp_named", "tmp_held", "tmp_protected", "tmp_young", "tmp_odd")))
    c.close()


def t_host_checks_again_before_acting():
    """The plan is bypassed: actions naming live and never-touched paths are handed straight to the host script."""
    root, P, mine = build()
    conf, c, roots = setup(root, P)
    hand = [("clean-target", k) for k in ("b_l6", "c_l6", "d_l6", "g_l6")] + [("remove-worktree", k) for k in ("b_wt", "c_wt", "a_kept", "a_cut", "a_notgit")] \
        + [("remove-family", k) for k in ("in_use", "fresh", "sample_project", "logs")] + [("delete-leftover", "a_l6"), ("clean-target", "a_clone"), ("remove-family", "a_l6")] \
        + [("remove-offload", k) for k in ("off_cwd", "off_env", "off_cmd", "off_young", "a_l6")] \
        + [("remove-gatearm", k) for k in ("arm_cwd", "arm_open", "arm_young", "arm_plain", "arm_target", "a_orphan", "off_dead")]
    acts = [{"action": a, "act": True, "path": P[k]} for a, k in hand]
    acts.append({"action": "remove-family", "act": True, "path": os.path.join(root, "review_lane-a")})
    acts.append({"action": "remove-family", "act": True, "path": os.path.join(root, "review_lane")})
    rc, out, err = runner(HOST, J.apply_script(conf, acts))
    res, start, end, _ = J.parse_results(out)
    by = {r["path"]: r for r in res}
    ok("the host script answers for every action and ends", rc == 0 and end is not None and len(res) == len(acts))
    ok("handed a live path, the host script removes NOTHING (wrong: %s)" % both_halves(P, ()), both_halves(P, ()) == [] and all(os.path.exists(P[k]) for k in GO))
    ok("no result says deleted or removed", not [r for r in res if r["result"] in ("deleted", "removed", "partial")])
    ok("slot b's target: skipped, the lock has a HOLDER", by[P["b_l6"]]["result"] == "skipped" and "lock is busy" in by[P["b_l6"]]["why"] and by[P["b_l6"]]["evidence"]["lock"] == "busy")
    ok("slot c's target: skipped, a process names the slot (its pid and cwd are the evidence)", "1 process(es) name the slot folder" in by[P["c_l6"]]["why"] and by[P["c_l6"]]["evidence"]["procs"][0][1] == "cwd")
    ok("slot d's target: skipped, CARGO_TARGET_DIR names it", by[P["d_l6"]]["evidence"]["procs"][0][1] == "env")
    ok("slot g's target: skipped, a command line names the slot", by[P["g_l6"]]["evidence"]["procs"][0][1] == "cmd")
    ok("a kept-* worktree is refused by name", by[P["a_kept"]]["result"] == "refused" and "kept-*" in by[P["a_kept"]]["why"])
    ok("a worktree under any other name is refused by name", by[P["a_cut"]]["result"] == "refused")
    ok("a row-named folder git does not know: failed and left, never rm", by[P["a_notgit"]]["result"] == "failed" and "left for a hand look" in by[P["a_notgit"]]["why"])
    ok("a family with a process inside: skipped", by[P["in_use"]]["result"] == "skipped" and "process(es) name it" in by[P["in_use"]]["why"])
    ok("a family with file activity inside the stale period: skipped", by[P["fresh"]]["result"] == "skipped" and "file activity" in by[P["fresh"]]["why"])
    ok("the never list is refused on the host too (sample_project, the row logs' folder)", by[P["sample_project"]]["result"] == "refused" and by[os.path.join(root, "review_lane")]["result"] == "refused")
    ok("a slot with a lock file is refused as a family", by[os.path.join(root, "review_lane-a")]["result"] == "refused")
    ok("a target is not a leftover, a clone is not a target, a target is not a family", [by[P["a_l6"]]["result"], by[P["a_clone"]]["result"]] == ["refused", "refused"])
    ok("an offload key with a process cwd inside: skipped", by[P["off_cwd"]]["result"] == "skipped" and by[P["off_cwd"]]["evidence"]["procs"][0][1] == "cwd")
    ok("an offload key a CARGO_TARGET_DIR names: skipped", by[P["off_env"]]["result"] == "skipped" and by[P["off_env"]]["evidence"]["procs"][0][1] == "env")
    ok("an offload key a command line names as offload/<key>/wt/: skipped", by[P["off_cmd"]]["result"] == "skipped" and by[P["off_cmd"]]["evidence"]["procs"][0][1] == "cmd")
    ok("an arm worktree with a process cwd inside: skipped", by[P["arm_cwd"]]["result"] == "skipped" and by[P["arm_cwd"]]["evidence"]["procs"][0][1] == "cwd")
    ok("an arm worktree with a file held open inside: skipped", by[P["arm_open"]]["result"] == "skipped" and by[P["arm_open"]]["evidence"]["procs"][0][1] == "fd")
    ok("an arm worktree written 12 h ago: skipped", by[P["arm_young"]]["result"] == "skipped" and "written since the plan" in by[P["arm_young"]]["why"])
    ok("an arm-folder entry git does not know: failed and left, never rm", by[P["arm_plain"]]["result"] == "failed" and os.path.isfile(os.path.join(P["arm_plain"], "f.txt")))
    ok("a cargo target, a slot's worktree and an offload key are each refused as an arm worktree",
       by[P["arm_target"]]["result"] == "refused" and by[P["a_orphan"]]["result"] == "refused" and by[P["off_dead"]]["result"] == "refused")
    ok("an offload key written 12 h ago: skipped", by[P["off_young"]]["result"] == "skipped" and "written since the plan" in by[P["off_young"]]["why"])
    # a temp batch handed straight to the host: only the dead entries go
    rc, out, err = runner(HOST, J.apply_script(conf, [{"action": "clean-tmp", "act": True, "path": P["tmpd"]}], keep_names=({"test-lanes", "fsl-gate.keepme"}, {"arm-scratch-"})))
    res = J.parse_results(out)[0]
    ok("a temp batch handed to the host: the dead entries go; the open file, the cwd, the bound socket, the keep list, the named, the young and the odd name all stay",
       res[0]["result"] == "deleted" and res[0]["evidence"]["count"] == 3 and not any(os.path.lexists(P[k]) for k in ("tmp_dead", "tmp_dead2", "tmp_deadfile"))
       and all(os.path.lexists(P[k]) for k in ("tmp_open", "tmp_cwd", "tmp_sock", "tmp_keep", "tmp_keep2", "tmp_named", "tmp_protected", "tmp_young", "tmp_odd", "tmp_dot",
                                                 "tmp_built", "tmp_lock", "tmp_fifo", "tmp_sockfile")))
    ok("the entry with an open file under it is whole: nothing inside it was touched", os.path.isfile(os.path.join(P["tmp_open"], "sub", "data")))
    rc, out, err = runner(HOST, J.apply_script(conf, [{"action": "clean-tmp", "act": True, "path": P["vtmp"]}], keep_names=({"check-chat-tests.held1"}, set())).replace("tmp\t" + P["vtmp"], "tmp\t" + os.path.dirname(P["a_clone"])))
    res = J.parse_results(out)[0]
    ok("a temp batch pointed at a folder that is not one of the temp folders is refused on the host", res[0]["result"] == "refused" and os.path.isdir(P["a_clone"]))
    # a row takes the slot between the plan and the act
    acts = [{"action": "clean-target", "act": True, "path": P["a_l6"]}, {"action": "remove-worktree", "act": True, "path": P["a_orphan"]}]
    open(os.path.join(root, "locks", "BUILD-VM-IN-USE-A.lock"), "w").write('WAITING {"id":"row-9"}\n')
    rc, out, err = runner(HOST, J.apply_script(conf, acts))
    res = J.parse_results(out)[0]
    ok("a row that queued for the slot after the plan: target and worktree both skipped", [r["result"] for r in res] == ["skipped", "skipped"] and os.path.isdir(P["a_l6"]) and os.path.isdir(P["a_orphan"]))
    open(os.path.join(root, "locks", "BUILD-VM-IN-USE-A.lock"), "w").write("")
    # REUSE-HOLD, lane 6's real form: ~/review_lane/raw/reuse-hold/<main row tag>.hold, one line
    #   target=<a slot's target> tag=<row tag> written=<epoch> ttl=<s> cap=<written + 12 h>
    hd = os.path.join(root, "review_lane", "raw", "reuse-hold")
    os.makedirs(hd)
    now = int(time.time())
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))     # noqa: E731

    def hold_file_(tag, target, written, ttl=2700, cap=None, log=None):
        for f in os.listdir(hd):
            os.chmod(os.path.join(hd, f), 0o644)
            os.remove(os.path.join(hd, f))
        for f in os.listdir(P["logs"]):
            if f.startswith("crapisched-"):
                os.remove(os.path.join(P["logs"], f))
        open(os.path.join(hd, tag + ".hold"), "w").write("target=%s tag=%s written=%d ttl=%d cap=%d\n" % (target, tag, written, ttl, written + 43200 if cap is None else cap))
        if log is not None:
            open(os.path.join(P["logs"], tag + ".log"), "w").write("REMOTE-RUN START sha=x\n== rc=0 step\n" + log)
        return os.path.join(hd, tag + ".hold")

    def seen():
        i_ = J.parse_inventory(runner(HOST, J.inventory_script(conf))[1])
        return i_["slots"]["review_lane-a"], i_["slots"]["review_lane-f"], {h["file"]: h for h in i_["holds"]}

    tag = "crapisched-f9fc4ba2-a"
    hold_file_(tag, P["a_l6"], now - 60)
    sa, sf, hs = seen()
    ok("a REUSE-HOLD whose row has not started and whose 45 minutes are not up is LIVE: its slot reads in use, the other slots do not",
       hs[tag + ".hold"]["state"] == "live" and (sa["lock1"], sa["lock2"]) == ("busy", "busy") and sa["lock_line"].startswith("REUSE-HOLD " + tag) and (sf["lock1"], sf["lock2"]) == ("idle", "idle"))
    rc, out, err = runner(HOST, J.apply_script(conf, acts + [{"action": "clean-target", "act": True, "path": P["a_guest"]}]))
    res = J.parse_results(out)[0]
    ok("the LIVE hold stays: handed straight to the host, both targets of the held slot and its worktree are skipped, with the hold as the reason",
       [r["result"] for r in res] == ["skipped", "skipped", "skipped"] and "REUSE-HOLD " + tag in res[0]["why"] and os.path.isdir(P["a_l6"]) and os.path.isdir(P["a_guest"]) and os.path.isdir(P["a_orphan"]))
    cf = dict(conf, protect=[P["protected"]], allow=[])
    i_ = J.parse_inventory(runner(HOST, J.inventory_script(conf))[1])
    pl = paths(J.plan(i_, cf, J.gather_references(i_, cf, HOST, c, roots=roots)), "clean-target")
    ok("the budget's plan leaves the held slot's targets out and still takes another idle slot's", P["a_l6"] not in pl and P["a_guest"] not in pl and P["f_l6"] in pl)
    hold_file_(tag, P["a_l6"], now - 7200, log="")
    ok("a hold whose row is still running (its log has no DETACHED-END) is live two hours after it was written", seen()[0]["lock1"] == "busy" and "its row is running" in seen()[0]["lock_line"])
    hold_file_(tag, P["a_l6"], now - 7200, log="DETACHED-END rc=0 utc=%s\n" % iso(now - 600))
    ok("a hold whose row ended 10 minutes ago is live for the rest of its 45 minutes", seen()[0]["lock1"] == "busy" and "its row ended, held 3" in seen()[0]["lock_line"])
    hold_file_(tag, P["a_l6"], now - 3 * 3600, log="DETACHED-END rc=0 utc=%s\n" % iso(now - 2 * 3600))
    sa, sf, hs = seen()
    ok("an EXPIRED hold does not protect: its row ended two hours ago", hs[tag + ".hold"]["state"] == "dead" and "expired" in hs[tag + ".hold"]["why"] and (sa["lock1"], sa["lock2"]) == ("idle", "idle"))
    hold_file_(tag, P["a_l6"], now - 3600)
    ok("an expired hold does not protect: written an hour ago and its row never started", seen()[2][tag + ".hold"]["state"] == "dead" and seen()[0]["lock1"] == "idle")
    hold_file_(tag, P["a_l6"], now - 13 * 3600, log="")
    sa, sf, hs = seen()
    ok("a hold OLDER THAN THE 12 h CAP does not protect, even with its row still running", hs[tag + ".hold"]["state"] == "dead" and "12 h cap" in hs[tag + ".hold"]["why"] and sa["lock1"] == "idle")
    hold_file_(tag, P["a_l6"], now - 13 * 3600, cap=now + 10 ** 6, log="")
    ok("... nor does one whose cap field says later than written + 12 h", seen()[0]["lock1"] == "idle")
    hf = hold_file_(tag, P["a_l6"], now - 60)
    os.chmod(hf, 0)
    sa, sf, hs = seen()
    ok("an UNREADABLE hold file protects (fail closed): every slot reads in use and the file is named", hs[tag + ".hold"]["state"] == "unreadable"
       and sa["lock1"] == "busy" and sf["lock1"] == "busy" and "cannot be read" in sf["lock_line"])
    rc, out, err = runner(HOST, J.apply_script(conf, [{"action": "clean-target", "act": True, "path": P["f_l6"]}]))
    ok("... and the host removes no target while it is there", J.parse_results(out)[0][0]["result"] == "skipped" and os.path.isdir(P["f_l6"]))
    os.chmod(hf, 0o644)
    open(hf, "w").write("not a hold line\n")
    ok("a hold file that does not parse protects every slot too", seen()[1]["lock1"] == "busy")
    os.utime(hf, (now - 13 * 3600,) * 2)
    ok("... until the file itself is over 12 h old (no hold lives past the cap)", seen()[1]["lock1"] == "idle" and seen()[2][tag + ".hold"]["state"] == "dead")
    hold_file_(tag, P["f_l6"], now - 60)
    ok("a live hold on ANOTHER slot's target does not hold this one", seen()[0]["lock1"] == "idle" and seen()[1]["lock1"] == "busy")
    hold_file_(tag, os.path.dirname(P["a_l6"]) + "b/remote-target-l6", now - 60)
    ok("a hold on a slot whose name only starts like this one's (review_lane-ab) does not hold this one", seen()[0]["lock1"] == "idle")
    hold_file_(tag, P["a_guest"], now - 60)
    ok("a live hold on either target of a slot makes the whole slot in use", seen()[0]["lock1"] == "busy")
    os.remove(os.path.join(hd, tag + ".hold"))
    os.chmod(hd, 0)
    ok("a hold folder that cannot be read protects every slot (fail closed)", seen()[0]["lock1"] == "busy" and seen()[1]["lock1"] == "busy")
    os.chmod(hd, 0o755)
    before_holds = sorted(os.listdir(hd))
    hold_file_(tag, P["a_l6"], now - 3 * 3600, log="DETACHED-END rc=0 utc=%s\n" % iso(now - 2 * 3600))
    rc, out, err = runner(HOST, J.apply_script(conf, acts[1:]))
    ok("with only a dead hold the slot is idle again: its orphan worktree goes; the janitor never removes a hold file, dead or not",
       J.parse_results(out)[0][0]["result"] == "removed" and os.path.isfile(os.path.join(hd, tag + ".hold")) and before_holds == [])
    os.remove(os.path.join(hd, tag + ".hold"))
    # the target's own build lock is held
    import fcntl
    lk = open(P["a_l6"] + ".buildlock")
    fcntl.flock(lk, fcntl.LOCK_EX)          # held by this test process, which names the slot nowhere: only the lock says "in use"
    rc, out, err = runner(HOST, J.apply_script(conf, acts[:1]))
    res = J.parse_results(out)[0]
    ok("a held build lock on the target: skipped", res[0]["result"] == "skipped" and "build lock is held" in res[0]["why"] and os.path.isdir(P["a_l6"])
       and res[0]["evidence"].get("buildlock") == "held")
    lk.close()
    # the restore line is read on the host before every target
    rc, out, err = runner(HOST, J.apply_script(dict(conf, restore_used_pct=100), acts[:1]))
    res = J.parse_results(out)[0]
    ok("the disk back at the restore line when the target's turn comes: skipped (the budget is read on the host, not trusted from the plan)",
       res[0]["result"] == "skipped" and "restore line" in res[0]["why"] and os.path.isdir(P["a_l6"]))
    # the load ceiling, and the urgent line under which it no longer holds
    rc, out, err = runner(HOST, J.apply_script(dict(conf, load_max=0), acts[:1]))
    res = J.parse_results(out)[0]
    ok("at or over the load ceiling: skipped", res[0]["result"] == "skipped" and "ceiling" in res[0]["why"] and os.path.isdir(P["a_l6"]))
    rc, out, err = runner(HOST, J.apply_script(dict(conf, load_max=0, urgent_used_pct=0), acts[:1]))
    res = J.parse_results(out)[0]
    ok("past the urgent line the delete goes ahead whatever the load", res[0]["result"] == "deleted" and not os.path.exists(P["a_l6"]))
    ok("... and its line says so: override DISK-OVERRIDE, the share of the disk used, load1 and the ceiling",
       res[0].get("override") == "DISK-OVERRIDE" and isinstance(res[0]["used_pct"], float) and 0 < res[0]["used_pct"] < 100 and isinstance(res[0]["load1"], (int, float)) and res[0]["ceiling"] == 0)
    rc, out, err = runner(HOST, J.apply_script(dict(conf, urgent_used_pct=0), [{"action": "clean-target", "act": True, "path": P["a_guest"]}]))
    res = J.parse_results(out)[0]
    ok("past the urgent line with the load UNDER the ceiling there is no override to report", res[0]["result"] == "deleted" and "override" not in res[0])
    rc, out, err = runner(HOST, J.apply_script(dict(conf, load_max=0), [{"action": "clean-target", "act": True, "path": P["f_l6"]}, {"action": "delete-leftover", "act": True, "path": P["a_leftover"]}]))
    res = J.parse_results(out)[0]
    ok("a target stopped by the ceiling carries no override; a leftover goes at ANY load and carries none either (the override is the budget's alone)",
       [r["result"] for r in res] == ["skipped", "deleted"] and "ceiling" in res[0]["why"] and not any("override" in r for r in res) and os.path.isdir(P["f_l6"]))
    for p in mine:
        stop(p)
    c.close()


def t_guest_target_is_dated_again_on_the_host():
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, guest_idle_h=24)
    one = [{"action": "clean-target", "act": True, "path": P["a_guest"]}]
    deps = os.path.join(P["a_guest"], "debug", "deps")
    os.makedirs(deps, exist_ok=True)
    now = time.time()
    def written(h):
        age(P["a_guest"], 40 * 3600); os.utime(deps, (now - h * 3600, now - h * 3600))
    def result(cf):
        rc, out, err = runner(HOST, J.apply_script(cf, one))
        return J.parse_results(out)[0][0]
    written(23)
    r = result(conf)
    ok("GUEST host: written 23 h ago, by its deps folder alone: skipped, and still there", r["result"] == "skipped" and "written since the plan" in r["why"] and os.path.isdir(P["a_guest"]))
    written(25)
    lk = os.path.join(root, "locks", "BUILD-VM-IN-USE-A.lock")
    was = open(lk).read(); open(lk, "w").write("HOLDER {}\n")
    r = result(conf)
    ok("GUEST host: 25 h old but a row holds the slot: still there", r["result"] == "skipped" and os.path.isdir(P["a_guest"]))
    open(lk, "w").write(was)
    r = result(conf)
    ok("GUEST host: 25 h old and the slot idle: gone, and the slot's l6 target is not touched", r["result"] == "deleted" and not os.path.exists(P["a_guest"]) and os.path.isdir(P["a_l6"]))
    c.close()


def t_each_slot_action_reads_proc_afresh():
    """A row that starts AFTER the script's first scan and before a later action must still be seen: the liveness check
    is immediately before each action, not once a pass."""
    import threading
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    c.close()
    for x in (".armed", ".want", ".ready", ".done"):
        if os.path.exists(RM_HOOK + x):
            os.remove(RM_HOOK + x)
    late = []

    def row_starts():           # when the first action's delete begins, a row starts in slot f; only then may the delete go on
        for _ in range(600):
            if os.path.exists(RM_HOOK + ".want"):
                break
            time.sleep(0.05)
        late.append(hold(cwd=os.path.dirname(P["f_l6"])))
        time.sleep(0.4)
        open(RM_HOOK + ".ready", "w").close()

    open(RM_HOOK + ".armed", "w").close()
    th = threading.Thread(target=row_starts)
    th.start()
    acts = [{"action": "clean-target", "act": True, "path": P["a_l6"]}, {"action": "clean-target", "act": True, "path": P["f_l6"]},
            {"action": "clean-target", "act": True, "path": P["f_guest"]}]
    rc, out, err = runner(HOST, J.apply_script(conf, acts))
    th.join()
    os.remove(RM_HOOK + ".armed")
    res = J.parse_results(out)[0]
    ok("the first target goes (its slot was idle)", res[0]["result"] == "deleted" and not os.path.exists(P["a_l6"]))
    ok("a row that started in slot f while the first target was being deleted is SEEN by the next action's own scan: both of f's targets stay",
       [r["result"] for r in res[1:]] == ["skipped", "skipped"] and "process(es) name the slot folder" in res[1]["why"] and os.path.isdir(P["f_l6"]) and os.path.isdir(P["f_guest"]))
    for p in late:
        stop(p)


def t_every_pass_leaves_its_mark():
    """(B) the dead-man file and the janitor.pass event: written by every apply pass, whatever it did."""
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    last = J.state_path("disk-janitor.last")

    def one(conf, **kw):
        rec, _ = apply_pass(conf, c, roots, **kw)
        return rec, J.write_last({HOST: rec})

    rec, w = one(dict(conf, load_max=0, scopes="worktrees owners budget tmp"))
    ok("a pass of only load-bound scopes, over the ceiling, is skipped for load: ok, says so, removes nothing and writes the dead-man file",
       rec["ok"] and rec["result"].startswith("skipped for load") and os.path.isdir(P["a_leftover"]) and w["ok_t"] == w["t"] and json.load(open(last))["hosts"][HOST]["result"] == rec["result"])
    open(J.state_path("DISK-JANITOR-OFF"), "w").close()
    rec, w = one(conf)
    ok("DISK-JANITOR-OFF: the pass does nothing, says off, and still writes the dead-man file", rec["ok"] and rec["result"].startswith("off") and os.path.isdir(P["a_leftover"]) and w["hosts"][HOST]["result"].startswith("off"))
    os.remove(J.state_path("DISK-JANITOR-OFF"))
    open(os.path.join(T.STAGE89, "HOST-STOPPED-" + HOST), "w").close()
    reached = []
    rec, w = one(conf, runner_override=lambda h, s, timeout=0: (reached.append(h), (255, "", "reached"))[1])
    ok("a stopped host is not reached, and the pass is still on record", rec["ok"] and "stopped" in rec["result"] and reached == [])
    os.remove(os.path.join(T.STAGE89, "HOST-STOPPED-" + HOST))
    J.other_cleaner_active = lambda cfg: "unit l6-reclaim-loop.service"
    rec, w0 = one(conf)
    J.other_cleaner_active = lambda cfg: None
    ok("never two cleaners: with the old loop active the pass touches nothing and is a FAILED pass on record", rec["ok"] is False and "another cleaner" in rec["result"] and both_halves(P, ()) == [] and os.path.isdir(P["a_leftover"]))
    ok("a failed pass moves t but not ok_t (the watchdog can tell silent from failing)", w0["t"] >= w["t"] and w0["ok_t"] == w["ok_t"])
    rec, w1 = one(conf, runner_override=lambda h, s, timeout=0: (255, "", "ssh: connect to host timed out"))
    ok("an unreachable host: a failed pass on record, nothing decided", rec["ok"] is False and rec["result"].startswith("error: the inventory did not come back whole"))
    rec, w2 = one(conf, runner_override=lambda h, s, timeout=0: (0, "\n".join(runner(h, s)[1].splitlines()[:-1]), ""))
    ok("an inventory cut short: a failed pass, nothing touched", rec["ok"] is False and os.path.isdir(P["a_leftover"]) and log_lines() == [])
    J.other_cleaner_active = lambda cfg: "unit l6-reclaim-loop.service"
    rec3, _ = apply_pass(dict(conf, scopes=J.DEFAULTS["scopes"]), c, roots)
    J.other_cleaner_active = lambda cfg: None
    ok("with the shipped three scopes (budget off) the old loop does not stop the pass: it cleans slot targets, which those scopes never touch",
       rec3["ok"] and rec3["actions"] >= 8 and not any(os.path.lexists(P[k]) for k in GO3) and all(os.path.isdir(P[k]) for k in ("a_l6", "a_guest", "f_l6", "a_orphan", "stale_allowed", "tmp_dead")))
    rec, w3 = one(conf)
    ok("a working pass acts and resets ok_t", rec["ok"] and rec["actions"] > 0 and w3["ok_t"] == w3["t"])
    rec, w4 = one(conf)
    ok("a pass with nothing to do is ok and is on record too", rec["ok"] and rec["result"] == "nothing to do" and w4["ok_t"] == w4["t"])
    # through main(): the event and the file
    os.remove(last)
    T_ssh = T.ssh_host
    T.ssh_host = runner
    saved = (J.load_config, J.reference_roots)
    J.load_config = lambda *a, **k: dict(conf)
    J.reference_roots = lambda: roots
    try:
        n0 = c.execute("SELECT count(*) FROM events WHERE kind='janitor.pass'").fetchone()[0]
        rc = J.main(["--apply", "--host", HOST])
        c2 = T.db(readonly=True)
        n1 = c2.execute("SELECT count(*), max(data) FROM events WHERE kind='janitor.pass'").fetchone()
        written = json.load(open(last)) if os.path.exists(last) else {"hosts": {HOST: {}}}
        ok("main --apply: exit 0, one janitor.pass event in the store, the dead-man file written with the free bytes (a pass with nothing to do)",
           rc == 0 and n1[0] == n0 + 1 and json.loads(n1[1])["result"] == "nothing to do" and isinstance(written["hosts"][HOST].get("free_bytes"), int))
        if os.path.exists(last):
            os.remove(last)
        rc = J.main(["--dry", "--host", HOST])
        ok("main --dry: exit 0, no dead-man file, no new event (a hand dry run never looks like the service)", rc == 0 and not os.path.exists(last)
           and c2.execute("SELECT count(*) FROM events WHERE kind='janitor.pass'").fetchone()[0] == n1[0])
        c2.close()
    finally:
        T.ssh_host = T_ssh
        J.load_config, J.reference_roots = saved
    c.close()


def t_temp_batches_and_blind_passes():
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, tmp_batch=2)
    extra = [os.path.join(P["tmpd"], "sample_project-test-builder-%d" % n) for n in range(5000, 5004)]
    for e in extra:
        os.makedirs(e)
        os.utime(e, (time.time() - 30 * 3600,) * 2)
    for k, hours in (("tmp_dead", 50), ("tmp_deadfile", 49), ("tmp_open", 25), ("tmp_cwd", 25), ("tmp_sock", 25)):     # ten dead entries, in a known order
        os.utime(P[k], (time.time() - hours * 3600,) * 2)
    # no time left: nothing is started, and the pass says how many wait
    rec, _ = apply_pass(dict(conf, apply_budget_s=0), c, roots)
    ok("a pass with no time left starts nothing and says how many actions wait", rec["actions"] == 0 and "left for the next pass" in rec["result"] and both_halves(P, ()) == [] and os.path.isdir(P["a_leftover"]))
    # the reference grep not whole: the temp folders are not looked at; what needs no grep still goes; the pass is a failed pass on record
    bad = roots + [{"name": "gone", "dir": os.path.join(TMP, "no-such-folder"), "globs": ("*.sh",), "recursive": False}]
    rec, _ = apply_pass(conf, c, bad)
    ok("with the reference grep not whole, no temp entry goes, and no family, offload key or arm worktree is called unnamed",
       all(os.path.lexists(P[k]) for k in ("tmp_dead", "tmp_dead2", "tmp_deadfile", "vtmp_dead", "stale_allowed", "off_dead", "off_dead_plain", "arm_dead")))
    ok("... what needs no grep still goes (leftovers, idle targets)", not any(os.path.lexists(P[k]) for k in ("a_leftover", "a_l6")))
    ok("... and the pass is a FAILED pass on record that names what was not read", rec["ok"] is False and "NOT READ" in rec["result"] and "the reference grep" in rec["result"])
    # the batch cap: 2 entries of a folder a pass, oldest first
    rec, _ = apply_pass(conf, c, roots)
    left = sorted(n for n in os.listdir(P["tmpd"]) if n.startswith(("sample_project-test-builder-", "vkstage", "tmp.")))
    ok("a temp batch is capped (2 here): the two OLDEST dead entries of the folder go (9 days, 50 h), the next ones wait (49 h, 30 h)",
       not os.path.lexists(P["tmp_dead2"]) and not os.path.lexists(P["tmp_dead"]) and os.path.lexists(P["tmp_deadfile"])
       and len([n for n in left if n != "sample_project-test-builder-9999"]) == 5 and rec["tmp_removed"] == 3)
    for _ in range(3):
        rec, _ = apply_pass(conf, c, roots)
    left = sorted(n for n in os.listdir(P["tmpd"]) if n.startswith(("sample_project-test-builder-", "vkstage", "tmp.")))
    ok("three more passes clear the rest; the young entry is still there", left == ["sample_project-test-builder-9999"])
    c.close()
    # the store not readable: nothing in a slot goes
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    c.close()
    lines = []
    rec = J.one_pass(HOST, conf, "apply", conn=None, runner=runner, args=Args, out=lines.append, roots=roots, rr=T.RR)
    ok("without the store's row list no target and no worktree goes; leftovers, dead offload keys and temp entries still do; a failed pass on record",
       all(os.path.lexists(P[k]) for k in ("a_l6", "a_guest", "f_l6", "a_orphan")) and not any(os.path.lexists(P[k]) for k in ("a_leftover", "off_dead", "tmp_dead"))
       and rec["ok"] is False and "the store's row list" in rec["result"])


def t_override_is_logged_and_counted():
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    rec, _ = apply_pass(dict(conf, scopes="budget", load_max=0, urgent_used_pct=0), c, roots)
    L = [x for x in log_lines() if x.get("action")]
    ok("the budget scope, load at or over the ceiling and the disk past the urgent line: the pass acts, and EVERY target's JSON line carries override, used_pct, load1 and ceiling",
       rec["ok"] and rec["actions"] == len(L) >= 5 and all(x["action"] == "clean-target" and x.get("override") == "DISK-OVERRIDE" and isinstance(x.get("used_pct"), float)
                                                           and isinstance(x.get("load1"), (int, float)) and x.get("ceiling") == 0 for x in L))
    ok("the pass record counts them and says so", rec["overrides"] == len(L) and "(%d under DISK-OVERRIDE" % len(L) in rec["result"])
    w = J.write_last({HOST: rec})
    ok("the count is in the dead-man file", w["hosts"][HOST]["overrides"] == len(L))
    c.close()
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    rec, _ = apply_pass(dict(conf, scopes=J.DEFAULTS["scopes"], load_max=0, urgent_used_pct=0), c, roots)
    ok("reclaim, offload and gatearm at the same load and the same disk: they act, and NO line carries an override (the marker is the budget scope's alone)",
       rec["actions"] > 5 and rec["overrides"] == 0 and not [x for x in log_lines() if "override" in x])
    c.close()


def t_pacing_any_load_and_the_io_brake():
    """The reviewer's pacing rules of 13 Dec 2026: reclaim, offload and gatearm act at any load; real I/O pressure brakes."""
    def acted():
        return [x for x in log_lines() if x.get("action")]

    # (1) load far over the ceiling, no I/O pressure: the three scopes act; the load-bound scopes do not
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    rec, _ = apply_pass(dict(conf, load_max=0), c, roots)
    by = {}
    for x in acted():
        by.setdefault(x["action"], set()).add(x["result"])
    ok("load at or over the ceiling: the pass is NOT skipped; every leftover, dead offload key and dead arm worktree goes",
       rec["ok"] and rec["result"].startswith("applied") and by["delete-leftover"] == {"deleted"} and by["remove-offload"] == {"deleted"} and by["remove-gatearm"] == {"removed"}
       and not any(os.path.lexists(P[k]) for k in GO3))
    ok("... while the load-bound scopes wait for the ceiling: no target, no row worktree, no family and no temp batch",
       by["clean-target"] == {"skipped"} and by["remove-worktree"] == {"skipped"} and by["remove-family"] == {"skipped"} and by["clean-tmp"] == {"skipped"}
       and all(os.path.lexists(P[k]) for k in ("a_l6", "f_l6", "a_orphan", "stale_allowed", "tmp_dead")))
    ok("... and the pass counts what it did by scope", {k: v for k, v in rec["by_scope"].items()} == {"reclaim": 5, "offload": 5, "gatearm": 3})
    ok("(a) pressure low: no brake", rec["io_brakes"] == 0 and rec["io_braked_s"] == 0 and not [x for x in log_lines() if x.get("event")] and open(SLEEP_LOG).read() == "")
    first = log_lines()[0]
    ok("the FIRST log line of the pass is its head: the disk under the host root, its active I/O scheduler and whether ionice can work there",
       first.get("pass") == "start" and isinstance(first.get("scheduler"), str) and first["scheduler"] and isinstance(first.get("ionice_effective"), bool)
       and first.get("device") and first.get("io_brake_available") is True and first.get("io_avg10") == 1.5 and rec["scheduler"] == first["scheduler"])
    c.close()

    for one in ("reclaim", "offload", "gatearm"):      # each of the three by itself: a pass of only that scope is not skipped for load either
        root1, P1, _ = build(live_procs=False)
        conf1, c1, roots1 = setup(root1, P1, scopes=one, load_max=0)
        r1, _ = apply_pass(conf1, c1, roots1)
        ok("a pass of scope %s alone, load over the ceiling: it acts (%s)" % (one, r1["by_scope"]), r1["ok"] and r1["result"].startswith("applied") and r1["by_scope"].get(one, 0) >= 3)
        c1.close()
    ok("the three scopes that act at any load are named once", J.ANY_LOAD == ("reclaim", "offload", "gatearm"))

    # (b) pressure high, then low after one wait: one brake, then the pass goes on
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, scopes=J.DEFAULTS["scopes"])
    open(PSI, "w").write(PSI_HIGH)
    open(SLEEP_HOOK + ".clear", "w").close()
    rec, _ = apply_pass(conf, c, roots)
    ev = [x for x in log_lines() if x.get("event")]
    ok("(b) pressure over the line, then clear after one wait: ONE IO-BRAKE (60 s), then every action goes",
       rec["ok"] and rec["io_brakes"] == 1 and rec["io_braked_s"] == 60 and rec["actions"] == 13 and not any(os.path.lexists(P[k]) for k in GO3)
       and open(SLEEP_LOG).read().split() == ["60"])
    ok("... the brake is a line of the log with the pressure it read and the action it stood before", len(ev) == 1 and ev[0]["event"] == "IO-BRAKE" and ev[0]["avg10"] == 80.25
       and ev[0]["action_index"] == 1 and ev[0]["line"] == 30 and ev[0]["ts"].endswith("Z"))
    c.close()

    # (c) pressure high for the whole window: the pass ends cleanly and nothing is deleted
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, scopes=J.DEFAULTS["scopes"])
    open(PSI, "w").write(PSI_HIGH)
    open(SLEEP_HOOK + ".fast", "w").close()
    before = snapshot(root)
    rec, _ = apply_pass(conf, c, roots)
    ok("(c) pressure over the line for the whole 600 s window: ten brakes of 60 s, then the pass ENDS: result 'ended on IO-BRAKE', a clean pass on record",
       rec["ok"] and rec["result"].startswith("ended on IO-BRAKE") and rec["io_brakes"] == 10 and rec["io_braked_s"] == 600 and open(SLEEP_LOG).read().split() == ["60"] * 10)
    ok("... NOTHING was deleted, and every planned action is recorded as waiting", snapshot(root) == before and rec["actions"] == 0 and rec["waiting"] == rec["planned"] == 13 and acted() == [])
    ok("... the log has the ten brakes and the end", [x["event"] for x in log_lines() if x.get("event")] == ["IO-BRAKE"] * 10 + ["IO-BRAKE-END"])
    # ... and a brake that starts in the middle of a pass stops it there: what went before stays done
    os.remove(SLEEP_HOOK + ".fast")
    open(PSI, "w").write(PSI_LOW)
    os.remove(J.state_path("disk-janitor.jsonl"))
    open(RM_HOOK + ".armed", "w").close()
    for x in (".want", ".ready", ".done"):
        if os.path.exists(RM_HOOK + x):
            os.remove(RM_HOOK + x)
    import threading

    def pressure_rises():       # while the first delete runs, I/O pressure goes over the line and stays there
        for _ in range(600):
            if os.path.exists(RM_HOOK + ".want"):
                break
            time.sleep(0.05)
        open(PSI, "w").write(PSI_HIGH)
        open(SLEEP_HOOK + ".fast", "w").close()
        open(RM_HOOK + ".ready", "w").close()

    th = threading.Thread(target=pressure_rises)
    th.start()
    rec, _ = apply_pass(conf, c, roots)
    th.join()
    os.remove(RM_HOOK + ".armed")
    ok("pressure that rises DURING a pass: the action under way finishes, the brake stands before the next one, the pass ends there with 12 waiting",
       rec["result"].startswith("ended on IO-BRAKE") and rec["actions"] == 1 and rec["waiting"] == 12 and len(acted()) == 1 and rec["io_brakes"] == 10)
    c.close()

    # (d) the pressure file cannot be read: no brake, so the load ceiling holds for every action (fail closed)
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, scopes=J.DEFAULTS["scopes"], io_pressure_file=os.path.join(TMP, "no-such-pressure-file"))
    before = snapshot(root)
    rec, _ = apply_pass(dict(conf, load_max=0), c, roots)
    L = acted()
    ok("(d) pressure unreadable and load over the ceiling: the load ceiling holds for reclaim, offload and gatearm too; nothing goes",
       snapshot(root) == before and len(L) == 13 and all(x["result"] == "skipped" and "I/O pressure cannot be read" in x["why"] and "load ceiling" in x["why"] for x in L))
    first = log_lines()[0]
    ok("... and the pass's head says once that there is no IO-BRAKE and that the ceiling applies", first["io_brake_available"] is False and first["io_avg10"] is None
       and len(first["notes"]) == 1 and "IO-BRAKE not available" in first["notes"][0] and "load ceiling" in first["notes"][0])
    os.remove(J.state_path("disk-janitor.jsonl"))
    rec, _ = apply_pass(conf, c, roots)
    ok("pressure unreadable and load UNDER the ceiling: the pass acts as before", rec["actions"] == 13 and rec["io_brakes"] == 0 and not any(os.path.lexists(P[k]) for k in GO3))
    c.close()

    # the scheduler: ionice -c3 works only under bfq
    sysd = os.path.join(TMP, "sys", "block", "nvme0n1", "queue")
    os.makedirs(sysd, exist_ok=True)
    for text, sched, works in (("[none] mq-deadline kyber bfq\n", "none", False), ("none [mq-deadline] kyber bfq\n", "mq-deadline", False), ("none mq-deadline kyber [bfq]\n", "bfq", True)):
        open(os.path.join(sysd, "scheduler"), "w").write(text)
        root, P, mine = build(live_procs=False)
        conf, c, roots = setup(root, P, scopes="reclaim", scheduler_file=os.path.join(sysd, "scheduler"))
        rec, _ = apply_pass(conf, c, roots)
        first = log_lines()[0]
        ok("scheduler line %r: the pass record and the first log line say %s, ionice_effective %s, device nvme0n1" % (text.strip(), sched, works),
           (rec["scheduler"], rec["ionice_effective"], rec["device"]) == (sched, works, "nvme0n1") and (first["scheduler"], first["ionice_effective"]) == (sched, works))
        c.close()
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, scopes="reclaim", scheduler_file=os.path.join(sysd, "none-such"))
    rec, _ = apply_pass(conf, c, roots)
    ok("a scheduler that cannot be read is 'unknown', and ionice is then NOT called effective", rec["scheduler"] == "unknown" and rec["ionice_effective"] is False)
    c.close()


def t_max_actions_and_the_summary_line():
    import contextlib
    import io
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P, scopes=J.DEFAULTS["scopes"])
    c.close()
    T_ssh, saved = T.ssh_host, (J.load_config, J.reference_roots)
    T.ssh_host = runner
    J.load_config = lambda *a, **k: dict(conf)
    J.reference_roots = lambda: roots
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = J.main(["--apply", "--host", HOST, "--max-actions", "6"])
        line = [x for x in buf.getvalue().splitlines() if x.startswith("disk-janitor apply " + HOST)]
        L = [x for x in log_lines() if x.get("action")]
        ok("--max-actions 6: exactly six actions this run, in the order of a pass (five leftovers, then the oldest offload key)",
           rc == 0 and [x["action"] for x in L] == ["delete-leftover"] * 5 + ["remove-offload"] and sum(1 for k in GO3 if not os.path.lexists(P[k])) == 6)
        last = json.load(open(J.state_path("disk-janitor.last")))["hosts"][HOST]
        ok("the pass prints ONE summary line: free before and after in GB and GiB, actions by scope, the bytes freed by the before/after difference, io_brakes, elapsed seconds",
           len(line) == 1 and re.search(r"free [0-9.]+ GB \([0-9]+G\) -> [0-9.]+ GB \([0-9]+G\); freed by the difference -?[0-9.]+ GB; actions reclaim 5, offload 1; "
                                        r"io_brakes 0 \(0 s braked\); scheduler \S+ \(ionice (NOT )?effective\); elapsed [0-9]+ s$", line[0]) is not None)
        ok("... and the same figures are in the dead-man file", last["by_scope"] == {"reclaim": 5, "offload": 1} and last["io_brakes"] == 0 and isinstance(last["free_before"], int)
           and last["freed_by_difference"] == last["free_bytes"] - last["free_before"] and "scheduler" in last)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                J.main(["--apply", "--host", HOST, "--max-actions", "0"])
                bad = False
            except SystemExit:
                bad = True
        ok("--max-actions 0 is refused", bad)
    finally:
        T.ssh_host = T_ssh
        J.load_config, J.reference_roots = saved


def t_row_share_check():
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    c.close()
    r = subprocess.run(["bash", "-s"], input=J.row_check_script(conf, "a", 10 * GB), capture_output=True, text=True)
    ok("a row within its share: exit 0 and one report line", r.returncode == 0 and r.stdout.startswith("JANITOR-ROW-SHARE slot=a ") and "verdict=OK" in r.stdout
       and "remote-target-l6=" in r.stdout and "remote-target-guest=" in r.stdout and r.stdout.count("\n") == 1)
    r = subprocess.run(["bash", "-s"], input=J.row_check_script(conf, "a", 100_000), capture_output=True, text=True)
    ok("a row over its share: exit 3, verdict=OVER (both targets counted: 64 KB each, share 100 KB)", r.returncode == 3 and "verdict=OVER" in r.stdout)
    ok("the check ends nothing and removes nothing", os.path.isdir(P["a_l6"]) and os.path.isdir(P["a_guest"]))
    r = subprocess.run(["bash", "-s"], input=J.row_check_script(conf, "zz", 10 * GB), capture_output=True, text=True)
    ok("a slot that is not there: exit 4, verdict=UNKNOWN", r.returncode == 4 and "verdict=UNKNOWN" in r.stdout)


# ---------------------------------------------------------------- planted faults: the checks above can fail
def t_planted_faults_are_caught():
    # 1. liveness taken out of the PLAN: the plan now names live paths; the host's own check must still save them
    root, P, mine = build()
    conf, c, roots = setup(root, P)
    real = J.slot_idle
    J.slot_idle = lambda s, r: (True, {"lock": "planted"}, "")
    try:
        i = J.parse_inventory(runner(HOST, J.inventory_script(conf))[1])
        r = J.gather_references(i, dict(conf, protect=[P["protected"]], allow=["nostromo-l3-x"]), HOST, c, roots=roots)
        p = J.plan(i, dict(conf, protect=[P["protected"]], allow=["nostromo-l3-x"]), r)
        live_planned = [k for k in LIVE if P[k] in paths(p)]
        ok("PLANTED FAULT 1 (the plan's liveness check off): the plan-level check FAILS, it names live paths (%d of them)" % len(live_planned), len(live_planned) >= 8)
        rec, _ = apply_pass(conf, c, roots)
        lost = sorted(w.split(": ")[1] for w in both_halves(P, ()) if "live" in w)
        ok("... and the host's own check still saves every path whose row the HOST can see: the HOLDER, the cwd, the CARGO_TARGET_DIR and the "
           "command line. Only slot e is lost: its queued row is known to the store alone, which the fleet box reads (lost: %s)" % lost, lost == ["e_l6"])
    finally:
        J.slot_idle = real
    for x in mine:
        stop(x)
    c.close()
    # 2. liveness taken out of the HOST script as well: now the live paths are deleted and the both-halves check must FAIL
    root, P, mine = build()
    conf, c, roots = setup(root, P)
    real_apply = J.apply_script

    def mutant(cfg_, actions, keep_names=None):
        s = real_apply(cfg_, actions, keep_names=keep_names)
        a = 'if [ "$LS" != idle ]; then jstr "$LL"; WHY="the slot lock is'
        b = 'if [ "$NHIT" != 0 ]; then WHY="$NHIT process(es) name the slot folder"'
        d = 'if [ "$LS" != idle ]; then jstr "$LL"; WHY="the slot lock turned'
        assert a in s and b in s and d in s, "the planted fault no longer matches the host script"
        return (s.replace(a, 'if false; then jstr "$LL"; WHY="the slot lock is').replace(b, 'if false; then WHY="$NHIT process(es) name the slot folder"')
                .replace(d, 'if false; then jstr "$LL"; WHY="the slot lock turned'))

    J.slot_idle = lambda s, r: (True, {"lock": "planted"}, "")
    J.apply_script = mutant
    try:
        apply_pass(conf, c, roots)
        wrong = both_halves(P)
        ok("PLANTED FAULT 2 (liveness off in the plan AND, both lock reads and the process scan, on the host): the both-halves check FAILS, live paths are gone (%s)" % ", ".join(w.split(": ")[1] for w in wrong),
           len([w for w in wrong if w.startswith("GONE (live)")]) >= 6)
        ok("... the slot with a process cwd, the in-use target, the slot named on a command line, the queued slot and the busy slot's worktree are each among the losses",
           all("GONE (live): " + k in wrong for k in ("c_l6", "d_l6", "g_l6", "e_l6", "b_wt")))
        back = [x for x in act_lines() if x["path"] in (P["b_l6"], P["b_guest"])]
        ok("... and even then the read of the lock AFTER the rename puts the HOLDER slot's targets back (a third layer)",
           [x["result"] for x in back] == ["restored", "restored"] and os.path.isfile(os.path.join(P["b_l6"], "debug", "deps", "lib.rlib")))
    finally:
        J.slot_idle = real
        J.apply_script = real_apply
    for x in mine:
        stop(x)
    c.close()
    # 3. the never rules taken out of the plan: kept-* and protected paths are named
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    real_p, real_rx = J.protected_reason, J.ROW_WT
    J.protected_reason = lambda *a: None
    J.ROW_WT = J.re.compile(r"^(.{8}).*?(\d*)$")
    try:
        i = J.parse_inventory(runner(HOST, J.inventory_script(conf))[1])
        cf = dict(conf, protect=[P["protected"]], allow=["nostromo-l3-x", "l9-clean-tgt-main", "l9-clean-tgt-int"])
        try:
            p = paths(J.plan(i, cf, J.gather_references(i, cf, HOST, c, roots=roots)))
        except ValueError:
            p = [P["protected"], P["held"]]
        ok("PLANTED FAULT 3 (the protect and HOLD rules off): the plan-level check FAILS, it names the protected and the held family",
           P["protected"] in p and P["held"] in p)
    finally:
        J.protected_reason, J.ROW_WT = real_p, real_rx
    c.close()
    # 4. the dry promise: a "dry" pass that acted would be seen by the snapshot
    root, P, mine = build(live_procs=False)
    conf, c, roots = setup(root, P)
    before = snapshot(root)
    apply_pass(conf, c, roots)
    ok("PLANTED FAULT 4 (a dry pass that acts): the tree snapshot the dry test compares DOES differ after an acting pass", snapshot(root) != before)
    c.close()


TESTS = [v for k, v in sorted(globals().items(), key=lambda kv: kv[1].__code__.co_firstlineno if callable(kv[1]) and hasattr(kv[1], "__code__") else 0)
         if k.startswith("t_") and callable(v)]

if __name__ == "__main__":
    want = sys.argv[1:]
    try:
        for t in TESTS:
            if want and t.__name__ not in want:
                continue
            print("== " + t.__name__)
            t()
    finally:
        for p in list(procs):
            stop(p)
        shutil.rmtree(TMP, ignore_errors=True)
    print("FAILS", fails)
    sys.exit(1 if fails else 0)
