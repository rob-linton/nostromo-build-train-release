#!/usr/bin/env python3
"""The settings file for the janitor's budget scope. Run: python3 test-budget-conf.py [disk-janitor.conf]. No host, no network, no delete."""
import os, sys
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", "..", "lib")); sys.path.insert(0, H)      # the janitor beside this file
import disk_janitor as D
cfg = D.load_config(sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "disk-janitor.conf")); bad = 0
def ck(n, x):
    global bad
    print("ok  " if x else "FAIL", n); bad += not x
ck("every line is a known setting of the right kind", cfg["_ignored"] == [])
ck("budget is on, and the three scopes that were on still are", set(D.scopes_on(cfg)) == {"reclaim", "offload", "gatearm", "budget"})
ck("nothing else differs from the shipped policy", {k for k in D.DEFAULTS if cfg[k] != D.DEFAULTS[k]} == {"scopes", "load_max", "pick_recent_s", "never_patterns", "guest_idle_h"})
ck("the operator's line is unchanged: over 50 % used, down to 45 %", (cfg["start_used_pct"], cfg["restore_used_pct"]) == (50, 45))
R = {}
pr = lambda p: D.protected_reason("/home/builduser/" + p, cfg, R)
ck("a slot's lock queue is never a candidate", bool(pr("review_lane-3g/remote-target-l6.buildlock.queue")))
ck("a guest folder is a candidate now, held by its age alone", not pr("review_lane-1/remote-target-guest") and cfg["guest_idle_h"] == 24)
ck("its lock queue is not", bool(pr("review_lane-1/remote-target-guest.buildlock.queue")))
ck("the host script holds the 24 hours", "GUEST_IDLE_S=86400" in D.apply_script(cfg, []))
ck("a build folder still is", not pr("review_lane-4t/remote-target-l6"))
ck("kept worktrees, a cut and a release stay protected", all(pr("review_lane-4t/remote-wt/" + x) for x in ("kept-1", "cut-44", "release-44")))
inv = D.inventory_script(cfg)
ck("the host script measures and deletes under load 240", "240" in inv and "LOAD_MAX=80" not in inv and "LOADMAX=80" not in inv)
ck("it still stands back from lane 6's loop", "l6-reclaim-loop.service" in cfg["other_cleaner_units"])
print("failed", bad); sys.exit(bool(bad))
