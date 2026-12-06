#!/usr/bin/env python3
"""Mutants for prio_move.py: each must turn its self-test RED (exit 1). L6 3 Dec (XO: test + mutants before LIVE)."""
import subprocess, sys, tempfile, os, shutil
SRC = "/var/tmp/example-lane/rr/prio_move.py"
M = {
 "holders are candidates": ('            if w.get("lane") == "prio":\n                cands.append((_epoch(w.get("since_utc")) or now, x, i, w))',
                            '            if w.get("lane") == "prio":\n                cands.append((_epoch(w.get("since_utc")) or now, x, i, w))\n        if s.get("holder") and s["holder"].get("lane") == "prio":\n            cands.append((_epoch(s["holder"].get("since_utc")) or now, x, 0, s["holder"]))'),
 "no QUEUED check": ('if states.get(r["tag"]) == "QUEUED"]', ']'),
 "union waiter target allowed": ('elif any(a.get("lane") in ("union", "prio") for a in t["waiting"]): why = "has a union or prio waiter"', 'elif False: why = ""'),
 "young holder allowed": ('if age < HOLDER_MIN_AGE_MIN: return None', 'pass'),
 "pins ignored": ('if pin: out.append(("KEEP", tag, x, "", pin)); continue', 'pass'),
 "heavy ignored": ('elif hv and y not in heavy and y not in heavy_ok: why = "not a heavy slot"', 'elif False: why = ""'),
 "no per-target limit": ('taken.add(y)', 'pass'),
 "no anti-churn": ('need = REPEAT_GAIN_MIN if int(rec.get("moves", 0) or 0) >= 1 else MIN_GAIN_MIN', 'need = MIN_GAIN_MIN'),
 "whole row to hot host": ('            elif whole_row and host_of[y] in hot: why = "host over its cores: no whole-backend row moves there"', '            elif False: why = ""'),
 "hot host wins ties": ('rank = cost + (0.5 if host_of[y] in hot else 0)', 'rank = cost'),
 "overrunning target allowed": ('            if overrun(y): continue', '            pass'),
 "overdue floor only": ('return est - age if age < est else max(OVERDUE_LEFT_MIN, age - est)', 'return max(OVERDUE_LEFT_MIN, est - age)'),
 "fsc runs as gate rows": ('if re.search(r"full-surface-classification-lane\\.sh(?!\\+--self-test)|check-tests-lane|vector-security-suites", args): return "whole"', 'pass'),
}
bad = 0
for name, (a, b) in M.items():
    s = open(SRC).read()
    if s.count(a) != 1: print(f"MUTANT-SETUP-FAIL {name}: anchor count {s.count(a)}"); bad += 1; continue
    d = tempfile.mkdtemp(prefix="l6-pm-"); p = os.path.join(d, "prio_move.py")
    open(p, "w").write(s.replace(a, b))
    r = subprocess.run([sys.executable, "-I", p, "--self-test"], capture_output=True, text=True)
    killed = r.returncode == 1 and "PRIO-MOVE-TEST FAIL" in r.stdout
    print(("KILLED " if killed else "SURVIVED ") + name); bad += (not killed)
    shutil.rmtree(d, ignore_errors=True)
print("PRIO-MOVE-MUTANTS " + ("PASS" if bad == 0 else f"FAIL ({bad})")); sys.exit(1 if bad else 0)
