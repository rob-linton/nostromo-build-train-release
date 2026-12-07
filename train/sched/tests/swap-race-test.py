#!/usr/bin/env python3
"""swap-race-test.py [runs] [--no-window]: install-engine.sh --swap-equal while callers keep asking the picker through the
REAL hand-over lines (the installed picker file, with one string changed: the engine's path, so that it names the test
folder's pinned engine). The observer's race, 7 Dec 2026: a caller already past the picker's test for rr/SCHED-V3-ON when
the flag is taken away takes the mismatch branch, writes a fallback line and tries to move the flag aside; if the new flag
exists by then, it sets the NEW engine aside.
Each run: a throwaway folder with made-up hosts, eight caller loops, one swap between two engine files that decide the
same. Asserted at the end of each run: the tool exited 0; the flag names the new engine; no tripped flag; no fallback log
(the flag-off lines, if any, were set aside as their own file); every caller's exit code is one the picker gives.
With --no-window the tool's waits are set to 0 (only a test folder can do that): the runs then SHOW the race, if the
callers hit it. The picker's own window is a few milliseconds (it reads the flag, then hashes the engine file), so
--slow-hash widens it: the CALLERS (never the tool) get a sha256sum that waits 0.4 s first, which puts every caller
between "read the flag's name" and "compared it with the file" for most of its time. With --slow-hash --no-window the
race is expected in nearly every run; with --slow-hash alone the off window must still keep every run clean.
Nothing live is touched. Exit 0 = every run as expected (with --no-window: always 0, the count is the result)."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCHED = os.path.dirname(HERE)
PICKER = os.path.join(SCHED, 'slotpick.sh.install2-on-000000000000')
SRC = open(os.path.join(SCHED, 'pick.py')).read()
SAME = SRC + '\n# another file, the same decisions\n'
LIVE_ENGINE = '/home/reviewer/train-v3/sched/pick.py'
sha = lambda p: subprocess.run(['sha256sum', p], capture_output=True, text=True).stdout.split()[0]
BH = '#!/bin/bash\nHOME=$FIX/$1 bash -c "$3"\n'
CALLER = '''#!/bin/bash
cd "$RRD" || exit 9
while [ ! -e "$RRD/STOP-CALLERS" ]; do
  bash ./slotpick.sh b c 9 4 </dev/null >/dev/null 2>>"$T/err.$1"; echo $? >> "$T/rc.$1"
done
'''


def w(p, text, mode=None):
    with open(p, 'w') as f:
        f.write(text)
    if mode:
        os.chmod(p, mode)


def one(no_window, slow_hash=False):
    d = tempfile.mkdtemp(prefix='swap-race.')
    procs = []
    try:
        for sub in ('repo/sched/tests', 'rr', 'home/train-v3/sched', 'stub', 't'):
            os.makedirs(os.path.join(d, sub))
        for f in ('install-engine.sh', 'slotpick.sh'):
            shutil.copy(os.path.join(SCHED, f), os.path.join(d, 'repo/sched'))
        shutil.copy(os.path.join(HERE, 'diff-test.py'), os.path.join(d, 'repo/sched/tests'))
        w(os.path.join(d, 'repo/sched/pick.py'), SAME)
        pinned = os.path.join(d, 'home/train-v3/sched/pick.py')
        w(pinned, SRC)
        old = sha(pinned)
        w(os.path.join(d, 'home/train-v3/sched/PINNED'), '%s commit test installed 2026-12-07T04:25:03Z\n' % old)
        ptext = open(PICKER).read()
        assert ptext.count(LIVE_ENGINE) >= 1
        rr = os.path.join(d, 'rr')
        w(os.path.join(rr, 'slotpick.sh'), ptext.replace(LIVE_ENGINE, pinned))
        w(os.path.join(rr, 'SCHED-V3-ON'), old + '\n')
        w(os.path.join(rr, 'SCHED-V3-HEAD'), 'mode on\nasking 119\n')
        w(os.path.join(d, 'stub/systemctl'), '#!/bin/bash\ncase "$*" in *show*) echo "Mon 2026-12-07 15:25:00 AEDT";; *) echo active;; esac\n', 0o755)
        for h, slots in (('worker_a', 'bc'), ('worker_b', '94')):
            os.makedirs(os.path.join(d, 'fix', h, 'locks'))
            os.makedirs(os.path.join(d, 'fix', h, 'review_lane', 'detached'))
            w(os.path.join(d, 'fix', h, '.slotpick-hostload'), 'HOSTLOAD 20.0 96 2 20.0\n')
            for x in slots:
                os.makedirs(os.path.join(d, 'fix', h, 'review_lane-' + x, 'remote-target-l6', 'debug', 'deps'))
        w(os.path.join(d, 'bh.sh'), BH, 0o755)
        w(os.path.join(d, 'caller.sh'), CALLER, 0o755)
        T = os.path.join(d, 't')
        cenv = {'PATH': os.environ['PATH'], 'HOME': os.path.join(d, 'home'), 'RRD': rr, 'T': T, 'SLOTPICK_BH': os.path.join(d, 'bh.sh'),
                'FIX': os.path.join(d, 'fix'), 'SLOTPICK_LEDGER': os.path.join(rr, 'ledger'), 'SLOTPICK_ORDERED_FLAG': os.path.join(rr, 'NO-ORDERED'),
                'SLOTPICK_WAITERS': os.path.join(rr, 'w.tsv'), 'SLOTPICK_CLASS_DIR': rr, 'SLOTPICK_CLASS4_JSON': os.path.join(rr, 'c4.json'),
                'SLOTPICK_PRIO_FILE': os.path.join(rr, 'PRIO-PRS.txt'), 'SLOTPICK_HOLD_OK': '1'}
        if slow_hash:
            os.makedirs(os.path.join(d, 'slowbin'))
            w(os.path.join(d, 'slowbin', 'sha256sum'), '#!/bin/bash\nsleep 0.4\nexec /usr/bin/sha256sum "$@"\n', 0o755)
            cenv['PATH'] = os.path.join(d, 'slowbin') + ':' + cenv['PATH']
        for i in range(8):
            procs.append(subprocess.Popen(['bash', os.path.join(d, 'caller.sh'), str(i)], env=cenv, stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
        time.sleep(2)                                            # the callers are answered by the OLD engine first
        before = sum(len(open(os.path.join(T, f)).read().split()) for f in os.listdir(T) if f.startswith('rc.'))
        env = dict(os.environ, HOME=os.path.join(d, 'home'), SCHED_RR=rr, PATH=os.path.join(d, 'stub') + ':' + os.environ['PATH'], SWAP_EQUAL_TEST_N='6')
        if no_window:
            env.update(SWAP_EQUAL_TEST_OFF_MIN_S='0', SWAP_EQUAL_TEST_OFF_MAX_S='0')
        r = subprocess.run(['bash', os.path.join(d, 'repo/sched/install-engine.sh'), '--swap-equal', 'race test'], capture_output=True, text=True, env=env, timeout=900)
        time.sleep(3)                                            # and by the NEW engine after
        w(os.path.join(rr, 'STOP-CALLERS'), '')
        for p in procs:
            try:
                p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
        rcs = [x for f in os.listdir(T) if f.startswith('rc.') for x in open(os.path.join(T, f)).read().split()]
        names = os.listdir(rr)
        flag = os.path.join(rr, 'SCHED-V3-ON')
        res = {'rc': r.returncode, 'flag_new': os.path.exists(flag) and open(flag).read().split()[0] == sha(os.path.join(d, 'repo/sched/pick.py')),
               'pinned_new': sha(pinned) == sha(os.path.join(d, 'repo/sched/pick.py')),
               'tripped': [n for n in names if n.startswith('SCHED-V3-ON.tripped')], 'fallback': 'sched-v3-fallback.log' in names,
               'race_lines': sum(len(open(os.path.join(rr, n)).read().strip().split('\n')) for n in names if n.startswith('sched-v3-fallback.log.flag-off-')),
               'calls': len(rcs), 'calls_before': before, 'bad_rc': sorted(set(x for x in rcs if x not in ('0', '3', '4'))),
               'window': next((l for l in r.stdout.split('\n') if l.startswith('off window: flag off')), '')[:120],
               'last': (r.stdout + r.stderr).strip().split('\n')[-1][:140]}
        res['ok'] = res['rc'] == 0 and res['flag_new'] and res['pinned_new'] and not res['tripped'] and not res['fallback'] and not res['bad_rc'] and res['calls'] > before + 8
        return res
    finally:
        for p in procs:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        shutil.rmtree(d, ignore_errors=True)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    runs = int(a[0]) if a else 5
    no_window = '--no-window' in sys.argv
    slow = '--slow-hash' in sys.argv
    bad = 0
    for i in range(runs):
        s = one(no_window, slow)
        bad += not s['ok']
        print('%s run %d: tool exit %d; flag names the new engine: %s; tripped flags: %d; fallback log left: %s; flag-off lines set aside: %d; picker calls %d (%d before the swap), exit codes outside 0/3/4: %s; %s' % (
            'PASS' if s['ok'] else ('RACE SHOWN' if no_window else 'FAIL'), i + 1, s['rc'], s['flag_new'], len(s['tripped']), s['fallback'], s['race_lines'], s['calls'], s['calls_before'], s['bad_rc'] or 'none', s['window'] or s['last']), flush=True)
    if no_window:
        print('SWAP-RACE-TEST without the off window%s: %d of %d runs ended with the new engine set aside or the tool reporting a problem' % (' (callers with the slow hash)' if slow else '', bad, runs))
        return 0
    print('SWAP-RACE-TEST %s (%d runs, eight callers each%s)' % ('PASS' if not bad else 'FAIL', runs, ', callers with the slow hash' if slow else ''))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
