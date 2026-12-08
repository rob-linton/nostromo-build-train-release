#!/usr/bin/env python3
"""floor-mutants.py: can the class floor's tests fail? Each mutant is a copy of pick.py with ONE line of the rule
changed; test_floor.py must fail on it. Runs in a temp dir; nothing live is touched. Exit 0 = every mutant caught."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
GO = "        floor_go = fl_due and fl_row == OID and not ord_is_head() and not (head_go and HDC['mode'] == 'on')\n"
TEST = "    if ORD and not ord_is_head() and not (head_go and HDC['mode'] == 'on') and not floor_on and not cap_on:   # bash:279\n"
ON = "    floor_on = floor_go and FLC['mode'] == 'on'\n"
MARK = "    if ORD and floor_on:             # after the start line, so that this start is not counted towards the next floor start\n"
DEF = "    p = {'mode': 'observe', 'every': 3, 'over': 7200}\n"
REL = "        if int(f[1]) < 2:\n"
OVER = "        if now - int(f[2]) > over:\n"
MUTANTS = {
    'observe-decides': (ON, "    floor_on = floor_go\n"),
    'on-does-nothing': (ON, "    floor_on = False\n"),
    'not-due-still-goes': (GO, GO.replace('fl_due and ', '')),
    'any-row-past-the-time-goes': (GO, GO.replace('fl_row == OID', "fl_row is not None")),
    'head-rule-start-counted-as-floor': (GO, GO.replace(" and not (head_go and HDC['mode'] == 'on')", '')),
    'the-head-itself-marked-as-floor': (GO, GO.replace(' and not ord_is_head()', '')),
    'floor-row-still-waits': (TEST, TEST.replace(' and not floor_on', '')),
    'no-mark-written': (MARK, "    if False:\n"),
    'mark-before-the-start-line': ("    d.effects.append(('ledger', '%s %d' % (best, now)))                                   # bash:328\n" + MARK + "        d.effects.append(('ledger', '# %d FLOOR %s' % (now, OID[:120])))\n",
                                   MARK + "        d.effects.append(('ledger', '# %d FLOOR %s' % (now, OID[:120])))\n    d.effects.append(('ledger', '%s %d' % (best, now)))\n"),
    'due-one-start-early': ("    return n >= every - 1, n\n", "    return n >= every - 2, n\n"),
    'due-one-start-late': ("    return n >= every - 1, n\n", "    return n >= every, n\n"),
    'mark-does-not-reset-the-count': ("            if len(f) > 2 and f[2] == 'FLOOR':\n                n = 0\n", "            if False:\n                n = 0\n"),
    'any-comment-resets-the-count': ("            if len(f) > 2 and f[2] == 'FLOOR':\n", "            if len(f) > 2:\n"),
    'a-say-line-resets-the-count': ("            if len(f) > 2 and f[2] == 'FLOOR':\n", "            if len(f) > 2 and f[2].startswith('FLOOR'):\n"),
    'torn-lines-count-as-starts': ("        elif not f[0].startswith('#') and len(f) > 1 and is_digits(f[1]):\n", "        elif not f[0].startswith('#'):\n"),
    'release-row-passed-over': (REL, "        if False:\n"),
    'class-1-not-release': (REL, "        if int(f[1]) < 1:\n"),
    'class-2-counts-as-release': (REL, "        if int(f[1]) < 3:\n"),
    'time-boundary': (OVER, "        if now - int(f[2]) >= over:\n"),
    'time-ignored': (OVER, "        if True:\n"),
    'youngest-first': ("    for enq, wid in sorted(cand):\n", "    for enq, wid in sorted(cand, reverse=True):\n"),
    'not-asking-still-chosen': ("        f = byid[wid]\n        quiet = now - int(f[3])\n        if quiet > asking:\n", "        f = byid[wid]\n        quiet = now - int(f[3])\n        if False:\n"),
    'asking-boundary': ("        f = byid[wid]\n        quiet = now - int(f[3])\n        if quiet > asking:\n", "        f = byid[wid]\n        quiet = now - int(f[3])\n        if quiet >= asking:\n"),
    'capped-whole-crate-row-chosen': ("            passed.append((wid, 'a full test-suite row and every host is at the cap'))\n            continue\n        return wid, passed\n    return None, passed\n",
                                      "            passed.append((wid, 'a full test-suite row and every host is at the cap'))\n        return wid, passed\n    return None, passed\n"),
    'whole-crate-rows-left-out': ("        if TL_HINT.search(' ' + f[6] + ' ') and cap_full:\n            passed.append((wid, 'a full test-suite row and every host is at the cap'))\n            continue\n        return wid, passed\n    return None, passed",
                                  "        if TL_HINT.search(' ' + f[6] + ' '):\n            passed.append((wid, 'a full test-suite row and every host is at the cap'))\n            continue\n        return wid, passed\n    return None, passed"),
    'unreadable-line-skipped': ("            return None, [(wid, 'its line could not be read: no floor start')]\n", "            continue\n"),
    'cap-one-host-is-enough': ("        fl_cap = int(TLCAP) > 0 and all(", "        fl_cap = int(TLCAP) > 0 and any("),
    'default-mode-on': (DEF, DEF.replace("'observe'", "'on'")),
    'default-every': (DEF, DEF.replace("'every': 3", "'every': 4")),
    'default-over': (DEF, DEF.replace("'over': 7200", "'over': 3600")),
    'every-any-value': ("is_digits(f[1]) and 2 <= int(f[1]) <= 20:\n", "is_digits(f[1]):\n"),
    'over-any-value': ("is_digits(f[1]) and 1800 <= int(f[1]) <= 14400:\n", "is_digits(f[1]):\n"),
    'file-read-when-not-ordered': ("    FLC = floor_params(lk.floor) if ORD else None\n", "    FLC = floor_params(lk.floor)\n"),
    'file-never-read': ("    FLC = floor_params(lk.floor) if ORD else None\n", "    FLC = None\n"),
}


def main():
    missed, bad = [], []
    for name, (old, new) in MUTANTS.items():
        if SRC.count(old) != 1:
            bad.append('%s (the line occurs %d times)' % (name, SRC.count(old)))
            continue
        d = tempfile.mkdtemp(prefix='floor-mut-')
        try:
            shutil.copytree(HERE, os.path.join(d, 'tests'))
            open(os.path.join(d, 'pick.py'), 'w').write(SRC.replace(old, new))
            r = subprocess.run([sys.executable, '-B', os.path.join(d, 'tests', 'test_floor.py')], capture_output=True, text=True, timeout=120)
            if r.returncode == 0:
                missed.append(name)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    print('floor mutants: %d planted, %d caught' % (len(MUTANTS) - len(bad), len(MUTANTS) - len(bad) - len(missed)))
    for m in missed:
        print('  MISSED: ' + m)
    for b in bad:
        print('  NOT PLANTED: ' + b)
    return 1 if missed or bad else 0


if __name__ == '__main__':
    sys.exit(main())
