#!/usr/bin/env python3
"""Tests for train/bin/measure/hold_gate_shadow.py (pure judge)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bin', 'measure'))
import hold_gate_shadow as G

fails = 0


def check(name, ok):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name)
    fails += 0 if ok else 1


T0 = 1797360000   # 2026-12-15T19:20:00Z
S = [(T0, 50.0, 1.0), (T0 + 60, 50.0, 12.0), (T0 + 120, 80.0, 1.0), (T0 + 600, 60.0, 2.0)]
A = [(T0 + 5, 'l6one1', 'HOLD:'), (T0 + 30, 'l6one1', 'HOLD:'), (T0 + 61, 'l6one2', 'HOLD:'), (T0 + 121, 'l6one3', 'HOLD:'),
     (T0 + 600, 'l6one4', 'u'), (T0 + 601, 'l6one5', 'WAIT:'), (T0 + 5000, 'l6one6', 'HOLD:')]
h, low = G.judge(A, S, psi=5, ceil=75, base=56)
k = list(h)[0]
check("a HOLD at low pressure and load5 under the ceiling would go", h[k]['would-go'] == 2)
check("a HOLD at pressure 12 would not go", h[k]['holds'] == 4)
check("a HOLD at load5 80 (over the ceiling) would not go, though pressure is low", h[k]['would-go'] == 2)
check("held-minutes count a waiter once per minute (two polls in one minute = 1)", len(h[k]['held-min']) == 2)
check("an answer with no sample within 60 s is not judged", sum(x['holds'] for x in h.values()) == 4)
check("a pick at load5 60 > base 56 and pressure 2 is a low-pressure pick", [x[1] for x in low] == ['l6one4'])
check("a WAIT answer is neither a hold nor a pick", sum(x['picks-low'] for x in h.values()) == 1)
print("HOLD-GATE-SHADOW-TEST:", "PASS" if not fails else "FAIL %d" % fails)
sys.exit(1 if fails else 0)
