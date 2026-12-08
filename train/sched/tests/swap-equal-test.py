#!/usr/bin/env python3
"""swap-equal-test.py: install-engine.sh --swap-equal in a throwaway folder: when it swaps the engine under a live flag and
when it refuses. The differential it runs is the REAL tests/diff-test.py between the two engine files (10 scenarios here;
300 when the folder is the live one, which a test cannot lower). systemctl is a stub. Nothing live is touched.
Exit 0 = every case as expected."""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCHED = os.path.dirname(HERE)
PICKER = os.path.join(SCHED, 'slotpick.sh.install2-on-000000000000')
PICKER_FIRST = os.path.join(SCHED, 'slotpick.sh.handover-on-97b3c0d2')
SRC = open(os.path.join(SCHED, 'pick.py')).read()
SAME = SRC + '\n# another file, the same decisions\n'
DIFFERENT = SRC.replace("    JM = E('SLOTPICK_JOB_MIN', '15')\n", "    JM = E('SLOTPICK_JOB_MIN', '16')\n").replace('no start anywhere (exit 4; retry next round)', 'no start (exit 4; retry next round)')
assert DIFFERENT != SRC and DIFFERENT.count("'16')") == 1
HEAD = 'mode on\nasking 119\n# rr/SCHED-V3-HEAD: test copy\n'
sha = lambda p: subprocess.run(['sha256sum', p], capture_output=True, text=True).stdout.split()[0]

# name, new engine text, options, expect swapped
CASES = [
    ('the two engines decide the same, head rule on in the folder', SAME, {'head': HEAD}, True),
    ('the two engines decide the same, no v3 settings file', SAME, {}, True),
    ('the new engine decides differently', DIFFERENT, {'head': HEAD}, False),
    ('the engine is not deciding (no flag)', SAME, {'noflag': True}, False),
    ('the flag names another engine than the pinned one', SAME, {'flag': 'f' * 64}, False),
    ('a fallback log exists', SAME, {'touch': 'sched-v3-fallback.log'}, False),
    ('a tripped flag exists', SAME, {'touch': 'SCHED-V3-ON.tripped-20261207T000000Z'}, False),
    ('the lean-read settings file is live (rr/SCHED-V3-READ, mode lean) and the two engines decide the same under it', SAME, {'head': HEAD, 'write': ('SCHED-V3-READ', 'mode lean\n# test copy\n')}, True),
    ('the lean-read settings file is live and the new engine decides differently', DIFFERENT, {'write': ('SCHED-V3-READ', 'mode lean\n')}, False),
    ('a floor file in observe is live and the two engines decide the same under it', SAME, {'write': ('SCHED-V3-FLOOR', 'mode observe\n')}, True),
    ('a settings file changes while the differential runs', SAME, {'head': HEAD, 'write': ('SCHED-V3-READ', 'mode lean\n'), 'mutate_during': 'SCHED-V3-READ'}, 'moved'),
    ('the guard is not running', SAME, {'guard': 'inactive'}, False),
    ('the new engine does not compile', SAME + 'def broken(:\n', {}, False),
    ('the live picker carries the first hand-over lines', SAME, {'first_lines': True}, False),
    ('the test-mode file exists', SAME, {'touch': 'SCHED-V3-TESTMODE'}, False),
    ('the source is already the pinned engine', SRC, {}, None),
    # the flag-off race (observer, 7 Dec): a caller caught inside the hand-over lines writes a mismatch line while the flag is off
    ('a caller writes the expected mismatch line while the flag is off', SAME, {'head': HEAD, 'inject': "exit=112 reason=rr/SCHED-V3-ON names engine '' but the installed engine is '6ee02e1027b3' hint=l4t1 #1"}, 'race'),
    ('a REAL fault line is written while the flag is off', SAME, {'head': HEAD, 'inject': 'exit=111 reason=SCHED-V3 engine fault: boom hint=l4t1 #1'}, 'fault'),
]


def run(new, opt):
    d = tempfile.mkdtemp(prefix='swap-equal.')
    try:
        for sub in ('repo/sched/tests', 'rr', 'home/train-v3/sched', 'stub'):
            os.makedirs(os.path.join(d, sub))
        for f in ('install-engine.sh', 'slotpick.sh'):
            shutil.copy(os.path.join(SCHED, f), os.path.join(d, 'repo/sched'))
        shutil.copy(os.path.join(HERE, 'diff-test.py'), os.path.join(d, 'repo/sched/tests'))
        with open(os.path.join(d, 'repo/sched/pick.py'), 'w') as f:
            f.write(new)
        pinned = os.path.join(d, 'home/train-v3/sched/pick.py')
        with open(pinned, 'w') as f:
            f.write(SRC)
        with open(os.path.join(d, 'home/train-v3/sched/PINNED'), 'w') as f:
            f.write('%s commit test installed 2026-12-07T04:25:03Z\n' % sha(pinned))
        old = sha(pinned)
        ptext = open(PICKER_FIRST if opt.get('first_lines') else PICKER).read()
        assert ptext.count('/home/reviewer/train-v3/sched/pick.py') >= 1
        with open(os.path.join(d, 'rr/slotpick.sh'), 'w') as f:
            f.write(ptext.replace('/home/reviewer/train-v3/sched/pick.py', pinned))
        with open(os.path.join(d, 'stub/systemctl'), 'w') as f:
            f.write('#!/bin/bash\ncase "$*" in *show*) echo "Mon 2026-12-07 15:25:00 AEDT";; *) echo %s;; esac\n' % opt.get('guard', 'active'))
        os.chmod(os.path.join(d, 'stub/systemctl'), 0o755)
        if not opt.get('noflag'):
            with open(os.path.join(d, 'rr/SCHED-V3-ON'), 'w') as f:
                f.write((opt.get('flag') or old) + '\n')
        if opt.get('head'):
            with open(os.path.join(d, 'rr/SCHED-V3-HEAD'), 'w') as f:
                f.write(opt['head'])
        if opt.get('touch'):
            open(os.path.join(d, 'rr', opt['touch']), 'w').close()
        if opt.get('write'):
            with open(os.path.join(d, 'rr', opt['write'][0]), 'w') as f:
                f.write(opt['write'][1])
        env = dict(os.environ, HOME=os.path.join(d, 'home'), SCHED_RR=os.path.join(d, 'rr'), PATH=os.path.join(d, 'stub') + ':' + os.environ['PATH'],
                   SWAP_EQUAL_TEST_N='10', SWAP_EQUAL_TEST_OFF_MIN_S='1')
        inj = None
        if opt.get('inject'):          # stands in for a picker call caught by the flag-off: it appends its line as soon as the flag is gone
            w = ('while [ -e "$1/SCHED-V3-ON" ]; do sleep 0.02; done; echo "$(date -u +%Y%m%dT%H%M%SZ) $2" >> "$1/sched-v3-fallback.log"')
            inj = subprocess.Popen(['bash', '-c', w, '_', os.path.join(d, 'rr'), opt['inject']])
        mut = None
        if opt.get('mutate_during'):   # someone edits a settings file while the tool's differential is running
            mut = subprocess.Popen(['bash', '-c', 'sleep 3; echo "# edited meanwhile" >> "$1"', '_', os.path.join(d, 'rr', opt['mutate_during'])])
        r = subprocess.run(['bash', os.path.join(d, 'repo/sched/install-engine.sh'), '--swap-equal', 'trial reason'], capture_output=True, text=True, env=env, timeout=900)
        if mut:
            mut.wait()
        if inj:
            inj.kill()
        out = r.stdout + r.stderr
        flag = os.path.join(d, 'rr/SCHED-V3-ON')
        newsha = sha(os.path.join(d, 'repo/sched/pick.py'))
        flagw = open(flag).read().split()[0] if os.path.exists(flag) else None
        chg = open(os.path.join(d, 'rr/CHANGES.md')).read() if os.path.exists(os.path.join(d, 'rr/CHANGES.md')) else ''
        state = {'rc': r.returncode, 'flag': flagw, 'pinned': sha(pinned), 'old': old, 'new': newsha, 'changes': chg, 'out': out,
                 'prev': sha(pinned + '.prev') if os.path.exists(pinned + '.prev') else None,
                 'head': open(os.path.join(d, 'rr/SCHED-V3-HEAD')).read() if os.path.exists(os.path.join(d, 'rr/SCHED-V3-HEAD')) else None,
                 'leftover': [x for x in os.listdir(os.path.join(d, 'rr')) if x.startswith('.SCHED-V3-ON')],
                 'files': {x: open(os.path.join(d, 'rr', x)).read() for x in ('SCHED-V3-READ', 'SCHED-V3-FLOOR') if os.path.exists(os.path.join(d, 'rr', x))},
                 'fallback': os.path.exists(os.path.join(d, 'rr/sched-v3-fallback.log')),
                 'set_aside': [x for x in os.listdir(os.path.join(d, 'rr')) if x.startswith('sched-v3-fallback.log.flag-off-')]}
        return state
    finally:
        shutil.rmtree(d, ignore_errors=True)


def open_text(s, name):
    return s['files'].get(name)


def main():
    bad = 0
    for name, new, opt, want in CASES:
        s = run(new, opt)
        last = s['out'].strip().split('\n')[-1][:140]
        if want is True:
            ok = (s['rc'] == 0 and s['flag'] == s['new'] == s['pinned'] and s['prev'] == s['old'] and s['old'][:12] in s['changes'] and s['new'][:12] in s['changes']
                  and 'DIFF-TEST seed=' in s['changes'] and 'diverging=0' in s['changes'] and s['head'] == opt.get('head') and not s['leftover']
                  and 'SWAPPED ' in s['out'] and 'not restarted by the swap' in s['out']
                  and (('rr/SCHED-V3-HEAD is present and unchanged: mode on; asking 119' in s['out'] and 'HEAD[mode on; asking 119]' in s['out']) if opt.get('head')
                       else ('v3 settings on both sides: none' in s['out']) == (not opt.get('write')))
                  and (not opt.get('write') or ('%s[%s]' % (opt['write'][0].replace('SCHED-V3-', ''), opt['write'][1].split('\n')[0]) in s['out']
                                               and open_text(s, opt['write'][0]) == opt['write'][1])))
            what = 'swapped: flag and pinned engine are the new hash, the old one kept, CHANGES names both, head file untouched'
        elif want == 'race':
            ok = (s['rc'] == 0 and s['flag'] == s['new'] == s['pinned'] and not s['fallback'] and len(s['set_aside']) == 1 and not s['leftover']
                  and "1 caller(s) were inside the picker's hand-over lines when the flag went off" in s['out'] and 'SWAPPED ' in s['out'])
            what = 'swapped; the one mismatch line is kept in its own file and no fallback log is left'
        elif want == 'fault':
            ok = (s['rc'] == 3 and s['flag'] is None and s['pinned'] == s['new'] and s['fallback'] and not s['set_aside'] and not s['leftover']
                  and 'THE BASH PICKER DECIDES' in s['out'] and 'NOT the flag-off kind' in s['out'] and 'SWAPPED ' not in s['out'])
            what = 'stopped with the flag OFF and said so: the new engine is pinned, the fault line is left to be read'
        elif want == 'moved':
            ok = (s['rc'] != 0 and s['pinned'] == s['old'] and s['flag'] == s['old'] and s['prev'] is None and not s['changes'] and not s['leftover']
                  and 'a v3 settings file' in s['out'] and 'changed while the differential ran' in s['out'] and 'diverging=0' in s['out'])
            what = 'refused after a clean differential: a settings file had changed under it; flag, pinned engine and CHANGES untouched'
        elif want is False:
            unchanged = s['pinned'] == s['old'] and s['prev'] is None and not s['changes'] and not s['leftover'] and s['flag'] == (None if opt.get('noflag') else (opt.get('flag') or s['old']))
            ok = s['rc'] != 0 and unchanged and 'REFUSE' in s['out'] and s['head'] == opt.get('head')
            what = 'refused: flag, pinned engine and CHANGES untouched'
        else:
            ok = s['rc'] == 0 and 'NOTHING-TO-DO' in s['out'] and s['pinned'] == s['old'] and s['flag'] == s['old'] and not s['changes']
            what = 'nothing to do, nothing changed'
        bad += not ok
        print('%s %s: %s (exit %d; %s)' % ('PASS' if ok else 'FAIL', name, what if ok else 'UNEXPECTED: ' + repr({k: (v[:12] if isinstance(v, str) and len(v) == 64 else v) for k, v in s.items() if k not in ('out', 'changes')}), s['rc'], last))
    print('SWAP-EQUAL-TEST %s (%d cases)' % ('PASS' if not bad else 'FAIL', len(CASES)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
