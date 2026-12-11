#!/usr/bin/env python3
"""test_guest_hold_wait.py: a guest call waits a SHORT time for a slot, then ends "not yet" (L6 11 Dec 2026, XO and observer YES).

Why: HOLD_WAIT_S = 14400 held one round "activating" for over an hour on two class-5 calls, so no other guest row launched.
At 90 the call gives up its turn, the round ends, and the next round's ask keeps the row's place (rr/slotpick-first-ask.tsv).

What runs: lane 6's REAL slotdefault.sh (GUEST_HOLD_SLOTDEFAULT, default /var/tmp/example-lane/rr/slotdefault.sh) is COPIED into a
temp folder beside a MADE-UP slotpick.sh that always answers HOLD and writes down each ask, and a made-up docsonly.sh. A made-up
queue-X script sources the copy, exactly as lane 6's commands do. Nothing real is picked or launched; no network. Takes ~2 min,
because slotdefault's own HOLD sleep (60 s) is kept as it is in production. GUEST_HOLD_QUICK=1 skips the timed part.
In plain English: proves a guest launch no longer blocks the round for hours and is read as "not yet", not "unknown"."""
import importlib.util, os, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
PROG = os.environ.get('GUEST_LAUNCH_UNDER_TEST') or os.path.join(HERE, '..', 'bin', 'guest_launch.py')
SD = os.environ.get('GUEST_HOLD_SLOTDEFAULT', '/var/tmp/example-lane/rr/slotdefault.sh')
sys.dont_write_bytecode = True
T = tempfile.mkdtemp(prefix='test-guest-hold-')
for d in ('state', 'rr/guest-state', 'arm_worker', 'fake-rr/lane_six', 'fake-rr/launch'):
    os.makedirs(os.path.join(T, d))
os.environ.update(TRAIN_V3_STATE=os.path.join(T, 'state'), TRAIN_RR=os.path.join(T, 'rr'), TRAIN_ARM_WORKER=os.path.join(T, 'arm_worker'),
                  TRAIN_GH=os.path.join(T, 'no-github'), TRAIN_PRODUCT_CLONE=os.path.join(T, 'no-clone'),
                  GUEST_ROWS_L6_RR=os.path.join(T, 'fake-rr'), GUEST_ROWS_LANE_SIX=os.path.join(T, 'fake-rr', 'lane_six'),
                  GUEST_ROWS_WAITERS=os.path.join(T, 'waiters.tsv'))
sys.path.insert(0, os.path.dirname(PROG))
spec = importlib.util.spec_from_file_location('guest_launch', PROG); GL = importlib.util.module_from_spec(spec); spec.loader.exec_module(GL)
bad = 0


def check(what, ok):
    global bad
    print(('PASS ' if ok else 'FAIL ') + what)
    bad += 0 if ok else 1


H = 'ab' * 20
check('HOLD_WAIT_S is 90 and CALL_TIMEOUT_S is 390', GL.HOLD_WAIT_S == 90 and GL.CALL_TIMEOUT_S == 390)
row = {'kind': 'l1-rows', 'name': 'a99901r', 'argv': ['timeout', '1', 'bash', 'queue-X-l1-rows.sh', 'a99901r', H, 'T:x|true'], 'env': {}}
call = GL.build_call(row, 99901, H, H)
check('the call asks lane 6 for a 90 s wait and a 390 s timeout, and for no wait-expired record',
      call['env'].get('SLOTPICK_HOLD_WAIT_S') == '90' and call['argv'][:2] == ['timeout', '390'] and call['env'].get('SLOTPICK_WX_RECORD') == '0')

if os.environ.get('GUEST_HOLD_QUICK') != '1':
    L = os.path.join(T, 'l6')
    os.makedirs(L)
    shutil.copy(SD, os.path.join(L, 'slotdefault.sh'))
    with open(os.path.join(L, 'docsonly.sh'), 'w') as f:
        f.write('l6_docsonly() { return 1; }\n')
    with open(os.path.join(L, 'slotpick.sh'), 'w') as f:
        f.write('#!/bin/bash\necho "ask $(date +%%s) ${SLOTPICK_TAGHINT}" >> %s/asks\necho HOLD\n' % L)
    with open(os.path.join(L, 'queue-X-fake.sh'), 'w') as f:
        f.write('#!/bin/bash\n. "$(dirname "$0")/slotdefault.sh"\necho "DETACHED-LAUNCH rc=0 tag=never-$L6_SLOT"\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('SLOTPICK_', 'L6_'))}
    env.update({k: v for k, v in call['env'].items() if k.startswith(('SLOTPICK_', 'L6_'))})
    env.update(SLOTPICK_WX_LOG=os.path.join(L, 'wait-expired.log'), SLOTPICK_WX_DIR=os.path.join(L, 'wait-expired'))
    env.pop('L6_HEADCHECK', None)
    since = time.time(); t0 = time.monotonic()
    p = subprocess.run(['timeout', '390', 'bash', os.path.join(L, 'queue-X-fake.sh'), H], env=env, cwd=L, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL)
    took = time.monotonic() - t0
    out = p.stdout + p.stderr
    asks = open(os.path.join(L, 'asks')).read().splitlines() if os.path.exists(os.path.join(L, 'asks')) else []
    hints = {a.split(' ', 2)[2] for a in asks}
    print('  took %.0f s, rc %d, %d asks, hints %s' % (took, p.returncode, len(asks), sorted(hints)))
    check('the call ends by itself in about 90 s (85-135 s: slotdefault re-asks every 60 s), not at the 390 s timeout',
          85 <= took <= 135 and p.returncode != 124)
    check('it asked the picker more than once, always with the SAME hint (so the first-ask age carries over)',
          len(asks) >= 2 and hints == {call['env']['SLOTPICK_TAGHINT']})
    verdict = GL.classify(p.returncode, out, 'a99901r-%s-' % H[:8], since, rr=os.path.join(T, 'fake-rr'))
    check('guest_launch reads the answer as "not yet" (HELD-NOT-LAUNCHED), never "unknown": %s' % (verdict[:2],), verdict[0] == 'not-yet')
    check('nothing launched (no DETACHED-LAUNCH)', 'DETACHED-LAUNCH' not in out)
    wx = os.path.join(L, 'wait-expired')
    check('no wait-expired .qx record for wx-replace to re-run (SLOTPICK_WX_RECORD=0)', not (os.path.isdir(wx) and os.listdir(wx)))

shutil.rmtree(T, ignore_errors=True)
print('TEST-GUEST-HOLD-WAIT %s' % ('PASS' if bad == 0 else 'FAIL (%d)' % bad))
sys.exit(1 if bad else 0)
