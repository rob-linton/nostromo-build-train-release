#!/usr/bin/env python3
"""Tests for train/bin/measure/poll_latency.py on a made-up answers log and store. Run: python3 train/tests/test_poll_latency.py
The case that motivated it (14 Dec 2026): the tool read the engine's decision log, silent since 9 Dec, and printed "0 starts"
for an hour with 81."""
import os, sqlite3, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(os.path.dirname(HERE), "bin", "measure", "poll_latency.py")
fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n)
    if not c: fails.append(n)
T = tempfile.mkdtemp(); ans = os.path.join(T, "answers.log"); db = os.path.join(T, "state.db")
B = 1797206400  # 2026-12-14T00:00:00Z
# picks at +0, +30 (no HOLD before it: started on first allowed ask), +100 (HOLD at +60 then pick: 40 s refused),
# +130 CRIT pick; WAIT / WAIT-UNLOCKED lines are ordering, not refusals; one line outside the window; one junk line
open(ans, "w").write("\n".join([
    "%d l6one1 4" % (B + 0),
    "%d coverx WAIT-UNLOCKED:" % (B + 10),
    "%d l1stkint #86447 WAIT-UNLOCKED:" % (B + 12),
    "%d l1stksync #86447 HOLD-NOT-A-WORD-HERE WAIT:" % (B + 15),
    "%d l6one2 WAIT:" % (B + 20),
    "%d l6one2 t" % (B + 30),
    "%d l1x HOLD:" % (B + 60),
    "%d l1x HOLD:" % (B + 90),
    "%d l1x 2f" % (B + 100),
    "%d l6one3 CRIT 6" % (B + 130),
    "%d late 9" % (B + 4000),
    "garbage line",
]) + "\n")
c = sqlite3.connect(db); c.execute("create table rows (tag text, host text, started_at real)")
c.executemany("insert into rows values (?,?,?)", [("a", "worker_b", B + 1), ("b", "worker_b", B + 31), ("c", "worker_b", B + 101),
                                                   ("d", "worker_b", B + 131), ("e", "worker_a", B + 50)])
c.commit(); c.close()
r = subprocess.run([sys.executable, TOOL, "2026-12-14T00:00:00Z", "2026-12-14T01:00:00Z", "--answers", ans, "--db", db],
                   capture_output=True, text=True)
o = r.stdout
print(o)
check("runs", r.returncode == 0)
check("counts 4 picks in the window, not 0 (the 14 Dec failure)", "4 picks in 60 min" in o)
check("counts the CRIT pick ('<hint> CRIT <slot>') as a pick and as CRIT", "(1 of them CRIT)" in o)
check("the line outside the window and the junk line are ignored", "late" not in o and "5 picks" not in o)
check("WAIT and WAIT-UNLOCKED are counted as answers", "'WAIT-UNLOCKED:': 2" in o and "'WAIT:': 2" in o)
check("a hint with spaces ('l1stkint #86447') is not read as a pick (14 Dec: 4,068 false picks)", "4 picks in 60 min" in o and "'PICK': 4" in o)
check("cross-check against the store: 4 starts on worker_b, the worker_a row left out", "4 row starts on worker_b" in o and "(picks minus starts: +0)" in o)
check("gaps: 2 started with no HOLD before, 1 had a HOLD first", "no HOLD before it: 2" in o and "a HOLD (an allowed row refused) first: 1" in o)
# idle = 30 (0->30) + 30 (30->60, first HOLD) + 30 (100->130) = 90; refused = 40 (60->100): 69% / 31%
check("time split: 69% before any allowed row asked, 31% refusals", "69% before any allowed row had asked, 31% refusals" in o)
r2 = subprocess.run([sys.executable, TOOL, "2026-12-14T02:00:00Z", "2026-12-14T03:00:00Z", "--answers", ans, "--db", db],
                    capture_output=True, text=True)
check("an empty window says NO PICKS and names the log path, never a silent 0", "NO PICKS in the window" in r2.stdout and ans in r2.stdout)
print("%d passed, %d failed" % (10 - len(fails), len(fails)))
sys.exit(1 if fails else 0)
