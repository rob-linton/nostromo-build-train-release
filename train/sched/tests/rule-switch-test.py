#!/usr/bin/env python3
"""rule-switch-test.py: place.sh and head.sh in a throwaway folder: what each writes, and when each refuses.
Nothing live is touched. Exit 0 = every case as expected."""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SCHED = os.path.dirname(HERE)
sys.path.insert(0, SCHED)
import pick  # noqa: E402


def main():
    bad = 0
    for script, flag, var, parse, extra_ok, extra_bad in (
            ('place.sh', 'SCHED-V3-PLACE', 'PLACE', pick.place_params, ['target', '85'], ['target', '95']),
            ('head.sh', 'SCHED-V3-HEAD', 'HEAD', pick.head_params, ['asking', '90'], ['asking', '120'])):
        d = tempfile.mkdtemp(prefix='rule-switch.')
        try:
            rr = os.path.join(d, 'rr'); os.makedirs(rr)
            old = os.path.join(d, 'old.py'); open(old, 'w').write('print("an engine that does not know the rule")\n')
            env = dict(os.environ, **{var + '_RR': rr, var + '_ENGINE': os.path.join(SCHED, 'pick.py')})
            f = os.path.join(rr, flag)

            def run(*a, engine=None):
                e = dict(env); e.update({var + '_ENGINE': engine} if engine else {})
                r = subprocess.run(['bash', os.path.join(SCHED, script)] + list(a), capture_output=True, text=True, env=e)
                return r.returncode, (r.stdout + r.stderr).strip()

            def ok(name, cond):
                nonlocal bad
                bad += not cond
                print('%s %s: %s' % ('PASS' if cond else 'FAIL', script, name))
            rc, out = run('observe', 'who', engine=old); ok('observe refuses when the pinned engine does not know the rule', rc == 1 and not os.path.exists(f))
            rc, out = run('on', 'who'); ok('on refuses when there is no rule file', rc == 1 and not os.path.exists(f))
            rc, out = run('observe', 'who'); ok('observe writes the file and the engine reads it as observe', rc == 0 and parse(open(f).read())['mode'] == 'observe')
            rc, out = run('observe', 'again'); ok('observe refuses when the file exists', rc == 1)
            rc, out = run('on', 'who'); ok('on refuses while the engine is not deciding', rc == 1 and parse(open(f).read())['mode'] == 'observe')
            open(os.path.join(rr, 'SCHED-V3-ON'), 'w').write('x\n')
            rc, out = run('on', 'who', *extra_bad); ok('on refuses an out-of-range setting', rc == 2 and parse(open(f).read())['mode'] == 'observe')
            rc, out = run('on', 'who', *extra_ok); p = parse(open(f).read())
            ok('on writes mode on and the setting, and the engine reads both', rc == 0 and p['mode'] == 'on' and float(p[extra_ok[0]]) == float(extra_ok[1]))
            rc, out = run('status'); ok('status says what is in force', rc == 0 and 'mode on' in out and 'knows the rule: yes' in out)
            rc, out = run('off', 'why'); ok('off sets the file aside under a dated name', rc == 0 and not os.path.exists(f) and any(n.startswith(flag + '.off-') for n in os.listdir(rr)))
            chg = open(os.path.join(rr, 'CHANGES.md')).read().strip().split('\n')
            ok('one CHANGES line per change (observe, on, off), each naming its undo or what is back', len(chg) == 3 and 'undo: rm rr/' + flag in chg[0] and 'undo: rm rr/' + flag in chg[1])
        finally:
            shutil.rmtree(d, ignore_errors=True)
    print('RULE-SWITCH-TEST %s' % ('PASS' if not bad else 'FAIL'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
