#!/usr/bin/env python3
"""Tests for train/bin/lastgreen.py: per-check last green from a made-up grade log. Run: python3 train/tests/test_lastgreen.py"""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOL = os.path.join(os.path.dirname(HERE), "bin", "lastgreen.py")
fails = []
def check(n, c):
    print(("PASS " if c else "FAIL ") + n)
    if not c: fails.append(n)
T = tempfile.mkdtemp(); log = os.path.join(T, "grade-tick.log"); out = os.path.join(T, "out")
open(log, "w").write("""== 2026-12-12T12:10:05Z main aaaaaaaa rc=1
GRADE G34 scripts/a.sh crschedg-aaaaaaaa GREEN (ok)
GRADE G34 scripts/b.sh crschedg-aaaaaaaa RED (verdict rc=1)
GRADE LINT crlint-aaaaaaaa T:clippy-workspace rc=0
GRADE STEPS crschedks-aaaaaaaa GREEN (3 steps)
== 2026-12-13T12:10:21Z main bbbbbbbb rc=1
GRADE G34 scripts/a.sh crschedg-bbbbbbbb RED (verdict rc=1)
GRADE G34 scripts/b.sh crschedg-bbbbbbbb GREEN (ok)
GRADE G34 scripts/c.sh crschedg-bbbbbbbb MISSING (row ended, no GATEEV line)
GRADE G34 scripts/d.sh crschedg-bbbbbbbb PENDING
GRADE LINT crlint-bbbbbbbb T:clippy-workspace rc=101
GRADE STEPS crschedks-bbbbbbbb RED ( rc=; row still running)
GRADE G34 scripts/a.sh crschedg-aaaaaaaa GREEN (a line about another commit)
== 2026-12-13T12:20:21Z int cccccccc rc=0
GRADE STEPS crschedi3bin-cccccccc GREEN (2 steps)
""")
r = subprocess.run([sys.executable, TOOL, "--log", log, "--out", out, "--repo", T], capture_output=True, text=True)
check("runs", r.returncode == 0)
rows = {}
for br in ("main", "int"):
    p = os.path.join(out, br + ".tsv")
    rows[br] = {l.split("\t")[0]: l.rstrip("\n").split("\t") for l in open(p) if not l.startswith("#")} if os.path.exists(p) else {}
m = rows["main"]
check("a gate green then red: last green is the older commit", m.get("G34 scripts/a.sh", [""] * 5)[1] == "aaaaaaaa" and m["G34 scripts/a.sh"][4] == "RED")
check("a gate red then green: newest GREEN, last green the newest", m.get("G34 scripts/b.sh", [""] * 5)[1] == "bbbbbbbb" and m["G34 scripts/b.sh"][4] == "GREEN")
check("MISSING counts as red, never green", m.get("G34 scripts/c.sh", [""] * 5)[1] == "-" and m["G34 scripts/c.sh"][4] == "RED")
check("PENDING is no verdict", "G34 scripts/d.sh" not in m)
check("lint step rc 0 green, rc 101 red", m.get("LINT T:clippy-workspace", [""] * 5)[1] == "aaaaaaaa" and m["LINT T:clippy-workspace"][4] == "RED")
check("a step row 'still running' is no verdict: the older green stays newest", m.get("STEPS crschedks", [""] * 5)[3] == "aaaaaaaa" and m["STEPS crschedks"][4] == "GREEN")
check("a line about another commit inside a tick is ignored", m["G34 scripts/a.sh"][3] == "bbbbbbbb")
check("branches kept apart", "STEPS crschedi3bin" in rows["int"] and "STEPS crschedi3bin" not in m)
r = subprocess.run([sys.executable, TOOL, "--log", log, "--out", os.path.join(T, "dry"), "--repo", T, "--dry"], capture_output=True, text=True)
check("--dry writes nothing", r.returncode == 0 and not os.path.exists(os.path.join(T, "dry")))
print(f"{len(fails)} failed" if fails else "all passed"); sys.exit(1 if fails else 0)
