#!/usr/bin/env python3
"""load1-mutants.py: can the 1-minute start rule's tests fail? Each mutant is a copy of pick.py with ONE line of the rule
changed; test_load1.py must fail on it. Runs in a temp dir; nothing live is touched. Exit 0 = every mutant caught."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
ON = "    S1ON = S1C is not None and S1C['mode'] == 'on'\n"
RVIF = "    if S1C is not None and S1C['mode'] == 'on':\n"
RVCMP = "            if h in L5 and float(L5[h]) > S1C['revert']:\n"
RVNONE = "                S1C = None\n                break\n    S1ON"
WIN = "    S1W = None if S1C is None else (S1C['window'] if S1C['window'] is not None else arith(PCHS))\n"
PK = "                    if place_slot_host(x) == h and ti is not None and ti > now - arith(PCHS):\n"
PKV = "                        picks.append([now - ti, awk_num(awk_v(c)) if CBKON else float(PCHG)])\n"
INW = "                inw = [p_ for p_ in picks if p_[0] < S1W]\n"
BASE = "                base1, name1 = (float(L1[h]), 'load1 %s' % L1[h]) if h in L1 else (float(L5[h]), 'load5 %s' % L5[h])\n"
EFF = "                eff1 = '%.2f' % (base1 + c1)\n"
OVER = "                over1 = float(eff1) > float(LH)\n"
OK5 = "                if rg == 0 and not over_hold:\n                    S1OK5.append(h)\n"
OK1 = "                if rg == 0 and not over1:\n                    S1OK1.append(h)\n"
DEC = "                if S1ON:             # the rule decides the hold on this host\n"
HW = "                    hold_why = '%s + %s in the last %ds = %s over hold %s' % (name1, cht1, S1W, eff1, LH) if over1 else ''\n"
INFO = "    if S1C is not None:              # recorded for every answer that reaches the pace step, a hold included\n"
DEF = "    p = {'mode': 'observe', 'window': None, 'revert': 92.0}\n"
PW = "        elif f[0] == 'window' and is_digits(f[1]) and 30 <= int(f[1]) <= 300:\n"
PR = "        elif f[0] == 'revert-over' and is_decimal(f[1]) and 80.0 <= float(f[1]) <= 96.0:\n"
PM = "        if f[0] == 'mode' and f[1] in ('observe', 'on'):\n            p['mode'] = f[1]\n        elif f[0] == 'window'"

MUTANTS = {
    'observe-decides': (ON, "    S1ON = S1C is not None\n"),
    'on-does-nothing': (ON, "    S1ON = False\n"),
    'observe-is-set-aside-too': (RVIF, "    if S1C is not None:\n"),
    'never-set-aside': (RVIF, "    if False:\n"),
    'set-aside-at-the-level-itself': (RVCMP, RVCMP.replace("> S1C['revert']", ">= S1C['revert']")),
    'set-aside-but-still-deciding': (RVNONE, "                break\n    S1ON"),
    'window-setting-ignored': (WIN, "    S1W = None if S1C is None else arith(PCHS)\n"),
    'window-default-sixty': (WIN, WIN.replace("else arith(PCHS))", "else 60)")),
    'picks-of-any-host': (PK, PK.replace("place_slot_host(x) == h and ", "")),
    'picks-of-any-age': (PK, PK.replace(" and ti > now - arith(PCHS)", "")),
    'flat-charge-when-by-kind-is-on': (PKV, PKV.replace("awk_num(awk_v(c)) if CBKON else float(PCHG)", "float(PCHG)")),
    'window-edge-included': (INW, INW.replace("< S1W", "<= S1W")),
    'window-not-applied': (INW, "                inw = picks\n"),
    'five-minute-load-under-the-rule': (BASE, BASE.replace("(float(L1[h]), 'load1 %s' % L1[h]) if h in L1 else ", "")),
    'charges-not-added': (EFF, "                eff1 = '%.2f' % base1\n"),
    'hold-edge-included': (OVER, OVER.replace("> float(LH)", ">= float(LH)")),
    'hold-is-eighty': (OVER, OVER.replace("float(LH)", "80.0")),
    'ok5-ignores-the-gap': (OK5, OK5.replace("rg == 0 and ", "")),
    'ok5-is-the-rule': (OK5, OK5.replace("not over_hold", "not over1")),
    'ok1-ignores-the-gap': (OK1, OK1.replace("rg == 0 and ", "")),
    'ok1-is-the-old-hold': (OK1, OK1.replace("not over1", "not over_hold")),
    'the-rule-decides-in-observe': (DEC, "                if True:\n"),
    'line-without-the-window': (HW, HW.replace(" in the last %ds", "").replace("cht1, S1W, eff1", "cht1, eff1")),
    'the-rule-never-holds': (HW, "                    hold_why = ''\n"),
    'nothing-recorded': (INFO, "    if False:\n"),
    'default-mode-on': (DEF, DEF.replace("'observe'", "'on'")),
    'default-window-sixty': (DEF, DEF.replace("'window': None", "'window': 60")),
    'default-revert-ninety-six': (DEF, DEF.replace("92.0", "96.0")),
    'window-twenty-nine-allowed': (PW, PW.replace("30 <= int", "29 <= int")),
    'window-three-hundred-and-one-allowed': (PW, PW.replace("<= 300:", "<= 301:")),
    'revert-under-eighty-allowed': (PR, PR.replace("80.0 <= float", "79.0 <= float")),
    'revert-over-ninety-six-allowed': (PR, PR.replace("<= 96.0:", "<= 97.0:")),
    'any-mode-word-taken': (PM, PM.replace("f[1] in ('observe', 'on')", "True")),
}


def main():
    bad = 0
    for name, (old, new) in MUTANTS.items():
        if SRC.count(old) != 1:
            print('MUTANT %s: NOT PLANTED (the line occurs %d times)' % (name, SRC.count(old)))
            bad += 1
            continue
        d = tempfile.mkdtemp(prefix='load1-mut-')
        try:
            os.makedirs(os.path.join(d, 'tests'))
            open(os.path.join(d, 'pick.py'), 'w').write(SRC.replace(old, new))
            for f in ('test_load1.py', 'test_decide.py'):
                shutil.copy(os.path.join(HERE, f), os.path.join(d, 'tests', f))
            r = subprocess.run([sys.executable, '-B', os.path.join(d, 'tests', 'test_load1.py')], capture_output=True, text=True, timeout=120)
            if r.returncode == 0:
                print('MUTANT %s: MISSED' % name)
                bad += 1
        finally:
            shutil.rmtree(d, ignore_errors=True)
    print('load1 mutants: %d planted, %d caught' % (len(MUTANTS), len(MUTANTS) - bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
