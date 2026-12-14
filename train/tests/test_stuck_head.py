#!/usr/bin/env python3
"""Tests for train/bin/measure/stuck_head.py on a made-up ledger and answers log. Run: python3 train/tests/test_stuck_head.py
The case (14 Dec 2026): slot-mover's probe "nohint|746036" was named head for 40 min, answered only WAIT, never picked."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(os.path.dirname(HERE), "bin", "measure", "stuck_head.py")
fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n)
    if not c: fails.append(n)
T = tempfile.mkdtemp(); rec = os.path.join(T, "recent"); ans = os.path.join(T, "answers")
B = 1797210000
L = []
for i in range(0, 1500, 60):   # the phantom: named head for 25 min, answered WAIT
    L.append("# %d WAIT: head is nohint|746036 (class 5, waiting %ds); you are l6one1 #1|9 (class 9), 3th (ordered picker); critical" % (B + i, i))
for i in range(0, 900, 60):    # a real head held by the load hold for 15 min: answered HOLD, not stuck
    L.append("# %d WAIT: head is l1real #86447|55 (class 5, waiting %ds); you are x|1 (class 5), 2th (ordered picker)" % (B + i, i))
for i in range(0, 900, 60):    # a head named 15 min that then picked: not stuck
    L.append("# %d WAIT: head is l6pick|56 (class 5, waiting %ds); you are x|1 (class 5), 2th (ordered picker)" % (B + i, i))
L.append("# %d WAIT: head is l2short|57 (class 5, waiting 1s); you are x|1 (class 5), 2th" % (B + 100))   # named once: not stuck
open(rec, "w").write("\n".join(L) + "\n")
open(ans, "w").write("\n".join([
    "%d nohint WAIT:" % (B + 30), "%d nohint WAIT:" % (B + 400),
    "%d l1real #86447 HOLD:" % (B + 50),
    "%d l6pick 2h" % (B + 880),
    "%d l9other CRIT 4" % (B + 600), "%d l9other2 t" % (B + 1200),
]) + "\n")
r = subprocess.run([sys.executable, TOOL, "60", "--recent", rec, "--answers", ans, "--now", str(B + 1800)], capture_output=True, text=True)
o = r.stdout; print(o)
check("runs", r.returncode == 0)
check("the phantom (named 25 min, only WAIT answers, no pick) is a STUCK HEAD", "STUCK HEAD: nohint" in o and "(24 min)" in o)
check("it counts the picks that went to others meanwhile", "3 picks went to others" in o)
check("a head answered HOLD (pace or load hold) is not stuck", "l1real" not in o)
check("a head that picked is not stuck", "l6pick" not in o)
check("a head named once is not stuck", "l2short" not in o)
r2 = subprocess.run([sys.executable, TOOL, "60", "--recent", rec, "--answers", ans, "--now", str(B + 1800), "--min-span", "3600"], capture_output=True, text=True)
check("under the span: says none, plainly", "stuck head: none" in r2.stdout)
print("%d passed, %d failed" % (7 - len(fails), len(fails)))
sys.exit(1 if fails else 0)
