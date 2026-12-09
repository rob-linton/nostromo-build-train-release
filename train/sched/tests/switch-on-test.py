#!/usr/bin/env python3
"""switch-on-test.py: install-engine.sh --switch-on in a throwaway folder: when it creates the flag and when it refuses.
The shadow view is a stand-in that prints the line under test; systemctl is a stub that says the guard is active.
Nothing live is touched. Exit 0 = every case as expected."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCHED = os.path.dirname(HERE)
PICKER = os.path.join(SCHED, 'slotpick.sh.install2-on-000000000000')      # the fixed hand-over lines
PICKER_FIRST = os.path.join(SCHED, 'slotpick.sh.handover-on-97b3c0d2')   # the first version, live since 6 Dec 12:10Z
LH = 'SWITCH-ON CONDITION (shadow part): NOT MET: a hold at the load hold compared'
CASES = [
    ('the shadow part is met', 'SWITCH-ON CONDITION (shadow part): MET', [], True, {}),
    ('only the load-hold item is missing, no waiver given', LH, [], False, {}),
    ('only the load-hold item is missing, waiver given', LH, ['--shadow-not-met-ok'], True, {}),
    ('two items missing, waiver given', 'SWITCH-ON CONDITION (shadow part): NOT MET: 2 h of shadow on the installed pair (have 1.90 h, since 04:25:49Z); a hold at the load hold compared', ['--shadow-not-met-ok'], False, {}),
    ('a RULE difference, waiver given', 'SWITCH-ON CONDITION (shadow part): NOT MET: 1 difference(s) on the installed pair (a difference of any class blocks)', ['--shadow-not-met-ok'], False, {}),
    ('the view prints nothing usable, waiver given', 'Traceback (most recent call last):', ['--shadow-not-met-ok'], False, {}),
    ('met, but the guard is not running', 'SWITCH-ON CONDITION (shadow part): MET', [], False, {'guard': 'inactive'}),
    ('met, but the pinned engine is not the source', 'SWITCH-ON CONDITION (shadow part): MET', [], False, {'other_engine': True}),
    ('met, but the test-mode file exists in the live folder', 'SWITCH-ON CONDITION (shadow part): MET', [], False, {'testmode': True}),
    ('met, but already on', 'SWITCH-ON CONDITION (shadow part): MET', [], False, {'already': True}),
    ('met, but rr/PICK-GAP carries a revert-over line (under the engine that bar would set the engine aside)', 'SWITCH-ON CONDITION (shadow part): MET', [], False, {'pick_gap': 'gap 60\nabove 60\nrevert-over 88\n'}),
    ('met, and rr/PICK-GAP is there WITHOUT a revert-over line (the file of 8 Dec: it only shortens the gap)', 'SWITCH-ON CONDITION (shadow part): MET', [], True, {'pick_gap': '# NO revert-over line, on purpose\ngap 30\nabove 80\n'}),
    ('met, and rr/PICK-GAP has the words only in a comment', 'SWITCH-ON CONDITION (shadow part): MET', [], True, {'pick_gap': '# revert-over 88 was taken out\ngap 30\n'}),
    ('met, but the live picker carries the FIRST hand-over lines (slot accepted only from the arguments)', 'SWITCH-ON CONDITION (shadow part): MET', [], False, {'first_lines': True}),
]


def run(line, extra, opt):
    d = tempfile.mkdtemp(prefix='switch-on.')
    try:
        for sub in ('repo/sched', 'repo/bin', 'rr', 'home/train-v3/sched', 'stub'):
            os.makedirs(os.path.join(d, sub))
        shutil.copy(os.path.join(SCHED, 'install-engine.sh'), os.path.join(d, 'repo/sched'))
        shutil.copy(os.path.join(SCHED, 'pick.py'), os.path.join(d, 'repo/sched'))
        shutil.copy(os.path.join(SCHED, 'pick.py'), os.path.join(d, 'home/train-v3/sched/pick.py'))
        if opt.get('other_engine'):
            open(os.path.join(d, 'home/train-v3/sched/pick.py'), 'a').write('\n# another version\n')
        shutil.copy(PICKER_FIRST if opt.get('first_lines') else PICKER, os.path.join(d, 'rr/slotpick.sh'))
        open(os.path.join(d, 'repo/bin/v3ctl.py'), 'w').write('print("Shadow, last 6 h: stand-in")\nprint(%r)\n' % line)
        open(os.path.join(d, 'stub/systemctl'), 'w').write('#!/bin/bash\necho %s\n' % opt.get('guard', 'active'))
        os.chmod(os.path.join(d, 'stub/systemctl'), 0o755)
        if opt.get('testmode'):
            open(os.path.join(d, 'rr/SCHED-V3-TESTMODE'), 'w').close()
        if opt.get('pick_gap'):
            open(os.path.join(d, 'rr/PICK-GAP'), 'w').write(opt['pick_gap'])
        if opt.get('already'):
            open(os.path.join(d, 'rr/SCHED-V3-ON'), 'w').write('x\n')
        env = dict(os.environ, HOME=os.path.join(d, 'home'), SCHED_RR=os.path.join(d, 'rr'), PATH=os.path.join(d, 'stub') + ':' + os.environ['PATH'])
        r = subprocess.run(['bash', os.path.join(d, 'repo/sched/install-engine.sh'), '--switch-on', 'trial reason'] + extra, capture_output=True, text=True, env=env)
        flag = os.path.join(d, 'rr/SCHED-V3-ON')
        on = (not opt.get('already')) and os.path.exists(flag) and open(flag).read().split()[0] == subprocess.run(['sha256sum', os.path.join(d, 'home/train-v3/sched/pick.py')], capture_output=True, text=True).stdout.split()[0]
        chg = os.path.exists(os.path.join(d, 'rr/CHANGES.md'))
        return r.returncode, on, chg, (r.stdout + r.stderr).strip().split('\n')[-1][:150]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    bad = 0
    for name, line, extra, want_on, opt in CASES:
        rc, on, chg, last = run(line, extra, opt)
        ok = (on == want_on) and ((rc == 0) == want_on) and (chg == want_on)
        bad += not ok
        print('%s %s: %s (exit %d; %s)' % ('PASS' if ok else 'FAIL', name, 'switched on, flag holds the engine hash, CHANGES line written' if on else 'refused, no flag, no CHANGES line', rc, last))
    print('SWITCH-ON-TEST %s (%d cases)' % ('PASS' if not bad else 'FAIL', len(CASES)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
