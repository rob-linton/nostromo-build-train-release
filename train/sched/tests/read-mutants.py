#!/usr/bin/env python3
"""read-mutants.py: can the host-read tests fail? Each mutant is a copy of pick.py with ONE place of the lean read changed;
test_read.py (pointed at it by READ_TEST_ENGINE) must fail on it. Runs in a temp dir; nothing live is touched.
Exit 0 = every mutant caught."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
MUTANTS = {
    'lean-whatever-the-penalties': ("    return int(cm) == 0 and int(cm2) == 0\n", "    return True\n"),
    'lean-asks-only-worker_as-penalty': ("    return int(cm) == 0 and int(cm2) == 0\n", "    return int(cm) == 0\n"),
    'lean-asks-only-worker_bs-penalty': ("    return int(cm) == 0 and int(cm2) == 0\n", "    return int(cm2) == 0\n"),
    'any-mode-word-is-lean': ("        return 'lean' if f == ['mode', 'lean'] else None\n", "        return 'lean'\n"),
    'a-later-line-can-turn-it-on': ("        return 'lean' if f == ['mode', 'lean'] else None\n", "        if f == ['mode', 'lean']:\n            return 'lean'\n"),
    'extra-words-accepted': ("        return 'lean' if f == ['mode', 'lean'] else None\n", "        return 'lean' if f[:2] == ['mode', 'lean'] else None\n"),
    'non-number-penalty-reads-as-zero': ("    if not is_digits(cm):\n        cm = '30'\n", "    if not is_digits(cm):\n        cm = '0'\n"),
    'engine-never-lean': ("    hs.lean = read_is_lean(base, env)\n", "    hs.lean = False\n"),
    'read-ignores-the-lean-flag': ("    rcmd = (RCMD_LEAN if lean else RCMD) % ' '.join(mine)\n", "    rcmd = RCMD % ' '.join(mine)\n"),
    'read-always-lean': ("    rcmd = (RCMD_LEAN if lean else RCMD) % ' '.join(mine)\n", "    rcmd = RCMD_LEAN % ' '.join(mine)\n"),
    'lean-still-lists': ('RCMD_LEAN = (RCMD.replace(_LS, "0")\n', 'RCMD_LEAN = (RCMD.replace(_LS, _LS)\n'),
    'lean-count-is-large': ('RCMD_LEAN = (RCMD.replace(_LS, "0")\n', 'RCMD_LEAN = (RCMD.replace(_LS, "1000")\n'),
    'cache-age-not-checked': ('"2>/dev/null || echo 0) )) -le 15 ]; then")', '"2>/dev/null || echo 0) )) -le 999999999 ]; then")'),
    'cache-age-bound-25': ('"2>/dev/null || echo 0) )) -le 15 ]; then")', '"2>/dev/null || echo 0) )) -le 25 ]; then")'),
    'no-pressure-line': ('.replace(_END, "echo TLCOUNT $n; echo PSI $(sed', '.replace(_END, "echo TLCOUNT $n; : $(sed'),
    'full-command-changed': ('"$(nproc) $(vmstat 1 2 | tail -n 1', '"$(nproc) $(vmstat 1 3 | tail -n 1'),
    'pressure-read-as-the-load': ("                d.info.setdefault('psi', {})[host] = [float(v) if is_decimal(v) else None for v in line.split()[1:4]]\n",
                                  "                d.info.setdefault('psi', {})[host] = [float(v) if is_decimal(v) else None for v in line.split()[1:4]]\n                h5 = line.split()[1]\n"),
    'new-log-fields-on-a-full-read': ("**({'read': i['read'], 'psi': i.get('psi')} if i.get('read') else {})})", "**{'read': i.get('read'), 'psi': i.get('psi')}})"),
    'lean-not-logged': ("    if getattr(hs, 'lean', False):\n        d.info['read'] = 'lean'\n", "    if False:\n        d.info['read'] = 'lean'\n"),
    'decision-reads-its-own-penalty-default': ("    CM, CM2 = cold_penalties(env)\n", "    CM, CM2 = '0', '0'\n"),
}


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for name, (a, b) in MUTANTS.items():
            if SRC.count(a) != 1:
                print('MUTANT %s: the line to change occurs %d times (expected 1): FIX THE RUNNER' % (name, SRC.count(a)))
                bad += 1
                continue
            p = os.path.join(d, 'pick_%s.py' % name.replace('-', '_'))
            with open(p, 'w') as f:
                f.write(SRC.replace(a, b))
            r = subprocess.run([sys.executable, '-B', os.path.join(HERE, 'test_read.py')], env=dict(os.environ, READ_TEST_ENGINE=p),
                               capture_output=True, text=True, timeout=600)
            tail = (r.stderr.strip().split('\n') or [''])[-1]
            caught = r.returncode != 0 and ('FAILED' in tail or 'Error' in r.stderr)
            print('MUTANT %s: %s (%s)' % (name, 'caught' if caught else 'NOT CAUGHT', tail[:80]))
            bad += 0 if caught else 1
    print('READ-MUTANTS %s (%d of %d caught)' % ('PASS' if not bad else 'FAIL', len(MUTANTS) - bad, len(MUTANTS)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
