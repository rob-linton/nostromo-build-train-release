#!/usr/bin/env python3
"""head-mutants.py: can the asking-head rule's tests fail? Each mutant is a copy of pick.py with ONE line of the rule
changed; test_head.py must fail on it. Runs in a temp dir; nothing live is touched. Exit 0 = every mutant caught."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, '..', 'pick.py')).read()
CAP = "        cap_full = int(TLCAP) > 0 and all(h in TLC and int(TLC[h]) >= int(TLCAP) for h in HOSTS)\n"
TEST = "    if ORD and not ord_is_head() and not (head_go and HDC['mode'] == 'on') and not floor_on and not cap_on:   # bash:279\n"
CAPPED = "        if cap_full and TL_HINT.search(' ' + f[6] + ' '):\n"
MUTANTS = {
    'asking-boundary': ("        if unseen > asking:\n", "        if unseen >= asking:\n"),
    'quiet-head-never-passed': ("        if unseen > asking:\n", "        if False:\n"),
    'every-head-passed': ("        if unseen > asking:\n", "        if True:\n"),
    'cap-state-ignored': (CAPPED, "        if TL_HINT.search(' ' + f[6] + ' '):\n"),
    'hint-ignored': (CAPPED, "        if cap_full:\n"),
    'capped-head-never-passed': (CAPPED, "        if False:\n"),
    'unreadable-line-passed-over': ("            return wid, passed                       # could not look: it stays the head\n", "            continue\n"),
    'walk-does-not-stop': ("            continue\n        return wid, passed\n    return (ranked[0]", "            continue\n        continue\n    return (ranked[0]"),
    'one-host-at-cap-is-enough': (CAP, CAP.replace('all(', 'any(')),
    'unread-host-counts-as-capped': (CAP, CAP.replace('h in TLC and', 'h not in TLC or')),
    'cap-boundary': (CAP, CAP.replace('>= int(TLCAP) for', '> int(TLCAP) for')),
    'no-cap-in-force-still-full': (CAP, CAP.replace('int(TLCAP) > 0 and ', '')),
    'observe-decides': (TEST, TEST.replace("(head_go and HDC['mode'] == 'on')", 'head_go')),
    'on-does-nothing': (TEST, TEST.replace(" and not (head_go and HDC['mode'] == 'on') and not floor_on", '')),
    'default-mode-on': ("    p = {'mode': 'observe', 'asking': 105}\n", "    p = {'mode': 'on', 'asking': 105}\n"),
    'default-asking': ("    p = {'mode': 'observe', 'asking': 105}\n", "    p = {'mode': 'observe', 'asking': 90}\n"),
    'asking-any-value': ("is_digits(f[1]) and 60 <= int(f[1]) <= 119:\n", "is_digits(f[1]):\n"),
    'real-head-logged-as-gained': ("        head_go = eff == OID and not ord_is_head()\n", "        head_go = eff == OID\n"),
    'hint-test-too-wide': ("TL_HINT = re.compile(r'check-tests-lane|", "TL_HINT = re.compile(r'l[0-9]tl[0-9]{4,6}|check-tests-lane|"),
    'rank-order-reversed': ("            O['ranked'] = [r.split('\\t')[2] for r in rows]", "            O['ranked'] = [r.split('\\t')[2] for r in reversed(rows)]"),
    'waiter-fields-from-the-old-file': ("            O['byid'] = {ln.split('\\t')[0]: ln.split('\\t') for ln in out}\n", "            O['byid'] = {}\n"),
    'file-read-when-not-ordered': ("    HDC = head_params(lk.head) if ORD else None\n", "    HDC = head_params(lk.head)\n"),
}


def main():
    d = tempfile.mkdtemp(prefix='head-mut.')
    os.makedirs(os.path.join(d, 'tests'))
    for f in ('test_head.py', 'test_decide.py'):
        shutil.copy(os.path.join(HERE, f), os.path.join(d, 'tests', f))
    missed = 0
    for name, (a, b) in MUTANTS.items():
        if SRC.count(a) != 1 or a == b:
            print('MUTANT %s: the text to change was not found once (update this check)' % name)
            missed += 1
            continue
        open(os.path.join(d, 'pick.py'), 'w').write(SRC.replace(a, b))
        r = subprocess.run([sys.executable, '-B', os.path.join(d, 'tests', 'test_head.py')], capture_output=True, text=True)
        ok = r.returncode != 0 and ('FAILED' in r.stderr)
        missed += not ok
        print('MUTANT %s: %s' % (name, 'caught (%s)' % r.stderr.strip().splitlines()[-1] if ok else 'NOT CAUGHT'))
    shutil.rmtree(d, ignore_errors=True)
    print('HEAD-MUTANTS %s (%d of %d caught)' % ('PASS' if not missed else 'FAIL', len(MUTANTS) - missed, len(MUTANTS)))
    return 1 if missed else 0


if __name__ == '__main__':
    sys.exit(main())
