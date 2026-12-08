#!/usr/bin/env python3
"""next-mutants.py: can the next-rows rule's tests fail? Each mutant is a copy of pick.py with ONE line of the rule
changed; test_next.py must fail on it. Runs in a temp dir; nothing live is touched. Exit 0 = every mutant caught."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
NXC = "    NXC = next_params(lk.nxt) if ORD else None\n"
NR = "        nr = next_rows(O['ranked'], O['byid'], now, (head_params(lk.head) or {'asking': 105})['asking'], NXC['rows'])\n"
POS = "        pos = nr.index(OID) + 1 if OID in nr else 0\n"
INFO = "        d.info['next'] = {'mode': NXC['mode'], 'rows': NXC['rows'], 'pos': pos, 'would_fastpoll': bool(pos) and not is_head}\n"
RET = "        return bool(pos) and not is_head and NXC['mode'] == 'on'\n"
S1 = "                d.out = 'HOLD-FASTPOLL' if ((ofast or nfast) and E('SLOTPICK_FASTPOLL_OK', '0') == '1') else 'HOLD'\n"
S2 = "            d.out = 'HOLD-FASTPOLL' if (nfast and E('SLOTPICK_FASTPOLL_OK', '0') == '1') else 'HOLD'\n"
W2 = "        nfast = next_fast(False)\n"
TXT = "            elif nfast and E('SLOTPICK_FASTPOLL_OK', '0') == '1':\n"
ASK = "        if now - int(f[3]) <= asking:\n"
BAD = "        if not f or len(f) < 4 or not is_digits(f[3]):\n            return []\n"
CAPN = "            if len(out) >= n:\n"
DEF = "    p = {'mode': 'observe', 'rows': 4}\n"
RNG = "        elif f[0] == 'rows' and is_digits(f[1]) and 1 <= int(f[1]) <= 8:\n"
MUTANTS = {
    'observe-decides': (RET, "        return bool(pos) and not is_head\n"),
    'on-does-nothing': (RET, "        return False\n"),
    'read-outside-the-ordered-picker': (NXC, "    NXC = next_params(lk.nxt)\n"),
    'everyone-is-next': (POS, "        pos = 1\n"),
    'position-off-by-one': (POS, "        pos = nr.index(OID) if OID in nr else 0\n"),
    'rows-setting-ignored': (NR, NR.replace("NXC['rows'])", "4)")),
    'asking-never-expires': (NR, NR.replace("(head_params(lk.head) or {'asking': 105})['asking']", "10 ** 9")),
    'the-head-recorded-as-a-next-row': (INFO, INFO.replace("bool(pos) and not is_head}", "bool(pos)}")),
    'wait-site-not-told': (W2, "        nfast = False\n"),
    'wait-site-told-without-asking-for-it': (S2, "            d.out = 'HOLD-FASTPOLL' if nfast else 'HOLD'\n"),
    'wait-site-always-told': (S2, "            d.out = 'HOLD-FASTPOLL' if E('SLOTPICK_FASTPOLL_OK', '0') == '1' else 'HOLD'\n"),
    'pace-site-not-told': (S1, S1.replace('(ofast or nfast)', 'ofast')),
    'pace-site-told-without-asking-for-it': (S1, S1.replace(" and E('SLOTPICK_FASTPOLL_OK', '0') == '1'", '')),
    'pace-site-the-head-loses-its-hint': (S1, S1.replace('(ofast or nfast)', 'nfast')),
    'line-never-said': (TXT, "            elif False:\n"),
    'line-said-to-everyone': (TXT, "            elif True:\n"),
    'line-said-to-a-caller-that-did-not-ask': (TXT, "            elif nfast:\n"),
    'asking-boundary': (ASK, "        if now - int(f[3]) < asking:\n"),
    'asking-ignored': (ASK, "        if True:\n"),
    'an-unreadable-line-is-skipped': (BAD, "        if not f or len(f) < 4 or not is_digits(f[3]):\n            continue\n"),
    'one-row-too-many': (CAPN, "            if len(out) > n:\n"),
    'default-rows-three': (DEF, "    p = {'mode': 'observe', 'rows': 3}\n"),
    'default-mode-on': (DEF, "    p = {'mode': 'on', 'rows': 4}\n"),
    'rows-zero-allowed': (RNG, RNG.replace('1 <= int', '0 <= int')),
    'rows-nine-allowed': (RNG, RNG.replace('<= 8:', '<= 9:')),
}


def main():
    bad = 0
    for name, (old, new) in MUTANTS.items():
        if SRC.count(old) != 1:
            print('MUTANT %s: NOT PLANTED (the line occurs %d times)' % (name, SRC.count(old)))
            bad += 1
            continue
        d = tempfile.mkdtemp(prefix='next-mut-')
        try:
            os.makedirs(os.path.join(d, 'tests'))
            open(os.path.join(d, 'pick.py'), 'w').write(SRC.replace(old, new))
            for f in ('test_next.py', 'test_decide.py'):
                shutil.copy(os.path.join(HERE, f), os.path.join(d, 'tests', f))
            r = subprocess.run([sys.executable, '-B', os.path.join(d, 'tests', 'test_next.py')], capture_output=True, text=True, timeout=120)
            if r.returncode == 0:
                print('MUTANT %s: MISSED' % name)
                bad += 1
        finally:
            shutil.rmtree(d, ignore_errors=True)
    print('next mutants: %d planted, %d caught' % (len(MUTANTS), len(MUTANTS) - bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
