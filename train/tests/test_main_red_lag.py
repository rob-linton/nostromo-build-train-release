#!/usr/bin/env python3
"""Fixture test for train/bin/measure/main_red_lag.py: one chat red caught, then cleared; no git range (empty clone path)."""
import calendar, json, os, subprocess, sys, tempfile
d = tempfile.mkdtemp(); A, B, C = "a" * 40, "b" * 40, "c" * 40
open(f"{d}/runs.jsonl", "w").write("\n".join(json.dumps(x) for x in [
    {"mode": "main", "tip": A, "class": "GREEN", "verdict": f"TC-VERDICT GREEN tip={A} utc=2026-12-24T00:00:00Z"},
    {"mode": "main", "tip": B, "class": "RED", "verdict": f"TC-VERDICT RED tip={B} utc=2026-12-24T01:00:00Z reds: x"},
    {"mode": "int", "tip": B, "class": "RED", "verdict": f"TC-VERDICT RED tip={B} utc=2026-12-24T01:30:00Z reds: x"},
    {"mode": "main", "tip": C, "class": "GREEN", "verdict": f"TC-VERDICT GREEN tip={C} utc=2026-12-24T02:00:00Z"}]) + "\n")
open(f"{d}/red.log", "w").write(f"01:00:05Z node_a main rc=1 TC2 main bbbbbbbb TC-VERDICT RED mode=main tip={B} utc=2026-12-24T01:00:00Z reds: chat-test(foo_test.dart) secs=1 log=x\n")
env = dict(os.environ, MRL_RUNS=f"{d}/runs.jsonl", MRL_REDLOG=f"{d}/red.log", MRL_GIT=d, MRL_NOW=str(calendar.timegm((2026, 12, 24, 3, 0, 0))))
out = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "../bin/measure/main_red_lag.py"), "4"], env=env, capture_output=True, text=True).stdout
assert "3 main tip checks" in out, out
assert "main chat tests red: 1.0 h" in out, out
assert "chat-test:foo_test.dart" in out and "cleared 24 02:00Z (60 min after caught)" in out, out
print("ok")
