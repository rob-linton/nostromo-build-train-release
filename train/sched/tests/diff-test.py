#!/usr/bin/env python3
"""diff-test.py: differential test of the decision engine (pick.py behind its slotpick.sh shim) against the bash
picker (the union0 version), on randomised scenarios in the suites' stub-host fixture format.

  python3 diff-test.py [--n 600] [--seed 1] [--bash /var/tmp/lane_six/stage-union0/slotpick.sh.new] [--work DIR] [--keep]

For each scenario one state directory is generated (stub hosts, control files, ledger history, waiter file, class
files) and copied twice; the bash picker runs on one copy and the engine on the other, with the same arguments and
environment and the clock pinned for both (a stub `date` first on PATH for the bash picker and the stub hosts;
SCHED_V3_TEST_NOW for the engine). Compared, byte for byte: stdout, exit code, stderr, and every file of the state
directory afterwards (the ledger, the waiter file, every control file and its name, so a self-revert's rename is
compared too).

Normalisations (every one):
  1. stderr lines that are bash's own error reports ("<script>: line N: ..."), which name the script path and line
     number: dropped from the bash side and counted (the decision after such an error IS still compared).
  2. the two state directories have different paths; no compared text contains them.
Nothing else: the pid in a waiter id is the same for both runs because both are children of this process, and the
epochs are equal because the clock is pinned.

Nothing here touches a live path: every run is given SLOTPICK_LEDGER, SLOTPICK_BH and every other path variable
inside its own state directory, and the scripts under test are copies in that directory.
"""
import hashlib
import re
import argparse
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM = os.path.join(os.path.dirname(HERE), 'slotpick.sh')
ENGINE = os.path.join(os.path.dirname(HERE), 'pick.py')
I1 = 'h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e'.split()
I2 = 'l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g'.split()
DEAD_PID = '4999999'          # above kernel.pid_max: never a live process

BH = '''#!/bin/bash
h=$1; f=$FIX/fail-$h
if [ -e "$f" ]; then n=$(cat "$f"); if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$f"; exit 255; fi; fi
HOME=$FIX/$h bash -c "$3"
'''
DATE = '''#!/bin/bash
# stub date: "now" is $FAKE_NOW unless the caller names a date with -d
for a in "$@"; do case "$a" in -d|--date|--date=*|-d*) exec /usr/bin/date "$@";; esac; done
exec /usr/bin/date -d "@$FAKE_NOW" "$@"
'''


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


def pick(r, *choices):
    return r.choice(choices)


LED_OPEN_WEIGHT = 0     # set by --led-open: extra 'led-open' entries in the focus draw (a ledger whose last line has no final newline)
TRIM_AGE_WEIGHT = 0     # set by --trim-age: how many extra 'trim-age' entries the focus draw gets (0 keeps every earlier seed's scenarios unchanged)


def gen(r, d, now, live_pid, me_pid):
    """Write one scenario's state under d; return (args, env additions, tags)."""
    env, tags = {}, []
    # ---- the bars first, so that a load can sit exactly on one (boundary scenarios) -------------------------------
    lh_text = r.choice(['90\n', '70\n', '40\n', '# hold\n90.5\n', 'junk\n', '0.5\n', '0\n', '120\n', '85 note\n', '', '60']) if r.random() < 0.4 else None
    lh = {None: 90.0, '90\n': 90.0, '70\n': 70.0, '40\n': 40.0, '# hold\n90.5\n': 90.5, '120\n': 120.0, '85 note\n': 85.0, '60': 60.0}.get(lh_text, 90.0)
    bars = [lh, lh, lh + 0.1, lh - 0.1, 48, 48, 47.9, 85, 85.1, 30, 100, 60.5, 70, 20, 85.5, 99.5, lh - 10, lh - 20, lh - 5, lh - 2.5, lh - 30,
            54, 64, 64.1, 59, 49, 44, 29.5, 124.8, 0]
    boundary = r.random() < 0.4
    # ---- stub hosts ------------------------------------------------------------------------------------------
    used = {'worker_a': r.sample(I1, r.randint(1, 6)), 'worker_b': r.sample(I2, r.randint(1, 6))}
    loadmode = r.choice(['calm', 'calm', 'calm', 'calm', 'mid', 'mid', 'mid', 'near', 'over1', 'over2', 'overboth', 'wide'])
    for host in ('worker_a', 'worker_b'):
        hd = os.path.join(d, 'fix', host)
        os.makedirs(os.path.join(hd, 'locks'), exist_ok=True)
        if loadmode == 'calm':
            l5 = r.uniform(0, 40)
        elif loadmode == 'mid':
            l5 = r.uniform(40, 80)
        elif loadmode == 'near':
            l5 = r.uniform(78, 92)
        elif loadmode == 'over1':
            l5 = r.uniform(91, 130) if host == 'worker_a' else r.uniform(0, 89)
        elif loadmode == 'over2':
            l5 = r.uniform(91, 130) if host == 'worker_b' else r.uniform(0, 89)
        elif loadmode == 'overboth':
            l5 = r.uniform(91, 130)
        else:
            l5 = r.uniform(0, 130)
        if boundary and r.random() < 0.7:
            l5 = max(0.0, r.choice(bars))
        l5s = r.choice(['%.1f', '%.2f', '%.0f', '%g']) % l5
        l1 = r.choice([l5s, '%.1f' % r.uniform(0, 260)])
        iow = r.choice([0, 1, 2, 5, 19, 20, 21, 25, 63])
        if boundary and r.random() < 0.3:
            l1 = r.choice(['124.8', '124.9', '125', '48', l5s])        # around 1.3 x 96 cores
        form = r.random()
        if form < 0.72:
            line = 'HOSTLOAD %s 96 %d %s' % (l1, iow, l5s)
        elif form < 0.86:
            line = 'HOSTLOAD %s 96 %d' % (l5s, iow)                    # 4 fields: field 1 stands in for load5
        elif form < 0.90:
            line = 'HOSTLOAD %s 96 %d %s extra' % (l1, iow, l5s)       # a 6th word: load5 is unreadable
        elif form < 0.94:
            line = 'HOSTLOAD junk x y'
        elif form < 0.97:
            line = 'HOSTLOAD %s 0 %d %s' % (l1, iow, l5s)
        else:
            line = 'NOLOAD'
        extra = ''
        if r.random() < 0.04:
            extra += 'TLCOUNT %d\n' % r.randint(0, 5)                  # an early TLCOUNT line wins over the counted one
        if r.random() < 0.03:
            extra += '%s %d %d -1\n' % (r.choice(used[host]), r.randint(0, 3), r.choice([0, 5, 1500]))
        w(os.path.join(hd, '.slotpick-hostload'), extra + line + '\n')
        for x in used[host]:
            if r.random() < 0.15:
                continue                                               # no deps dir, no lock file
            deps = os.path.join(hd, 'review_lane-' + x, 'remote-target-l6', 'debug', 'deps')
            os.makedirs(deps, exist_ok=True)
            nd = r.choice([0, 0, 0, 3, 40, 999, 1000, 1001])
            for i in range(nd):
                open(os.path.join(deps, 'f%d' % i), 'w').close()
            k = r.choice(['none', 'none', 'none', 0, 1, 1, 2, 3, 'since-fresh', 'since-stale', 'since-future', 'since-junk', 'waiting'])
            if k == 'none':
                continue
            lock = os.path.join(hd, 'locks', 'BUILD-VM-IN-USE-%s.lock' % x.upper())
            if isinstance(k, int):
                w(lock, 'HOLDER {}\n' * k)
            elif k == 'waiting':
                w(lock, 'HOLDER {}\n' + 'WAITING {}\n' * r.randint(1, 3) + 'other line\n')
            else:
                age = {'since-fresh': r.choice([r.randint(0, 44), 44, 45]), 'since-stale': r.choice([r.randint(46, 400), 46, 45]), 'since-future': -30, 'since-junk': 0}[k]
                ts = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - age * 60))
                if k == 'since-junk':
                    ts = 'not-a-date'
                w(lock, 'HOLDER {"id":"x","since_utc":"%s"}\n' % ts + 'WAITING {}\n' * r.choice([0, 0, 1]))
        if r.random() < 0.3:                                           # check-tests-lane rows resident (TL-CAP)
            det = os.path.join(hd, 'review_lane', 'detached')
            os.makedirs(det, exist_ok=True)
            for i in range(r.randint(1, 5)):
                w(os.path.join(det, 'row%d.sh' % i), r.choice(['scripts/check-tests-lane.sh x\n', 'scripts/check-tests-lane.sh x\n', 'other\n']))
                if r.random() < 0.4:
                    w(os.path.join(det, 'row%d.log' % i), r.choice(['DETACHED-END 0\n', 'running\n']))
        if r.random() < 0.06:
            w(os.path.join(d, 'fix', 'fail-' + host), r.choice(['1', '2', '99']))
    w(os.path.join(d, 'bh.sh'), BH)
    # ---- arguments ------------------------------------------------------------------------------------------
    allused = used['worker_a'] + used['worker_b']
    m = r.random()
    if m < 0.25:
        args = []
    elif m < 0.8:
        args = r.sample(allused, r.randint(1, len(allused)))
        if r.random() < 0.2:
            args += r.sample(I1 + I2, r.randint(1, 4))
    elif m < 0.9:
        args = [' '.join(r.sample(allused, r.randint(1, min(4, len(allused))))), r.choice(allused)]
    else:
        args = r.sample(allused, r.randint(1, len(allused))) + [r.choice(['zz', '3b', '3z', 'B', '', 'e e', '10'])]
    # ---- environment ----------------------------------------------------------------------------------------
    def maybe(p, name, *vals):
        if r.random() < p:
            env[name] = r.choice(vals)
    maybe(0.25, 'SLOTPICK_HEAVY', '1', '1', '0', '')
    maybe(0.15, 'SLOTPICK_HEAVY_SLOTS', ' ', 'c 4', ' '.join(r.sample(allused, min(3, len(allused)))), 'g a c 3b zz', 'b 9 n')
    maybe(0.15, 'SLOTPICK_HEAVY_OK', ' ', 'j', ' '.join(r.sample(allused, min(2, len(allused)))), 'e f 2b')
    maybe(0.45, 'SLOTPICK_DB', '0', '1', '', '2')
    maybe(0.5, 'SLOTPICK_HOLD_OK', '1', '1', '0')
    maybe(0.12, 'SLOTPICK_HOLD_FALLBACK', '1', '1', '0')
    maybe(0.3, 'SLOTPICK_FASTPOLL_OK', '1')
    prs = ['111', '222', '333', '444', '555', '85563', '15564', '15998']
    pr = r.choice(prs)
    hints = ['q.sh cover%s #%s' % (pr, pr), 'x #%s' % pr, 'queue-X-coversplit.sh %s %s scripts/check-tests-lane.sh cover%s' % (pr, 'a' * 40, pr),
             'queue-X-l9union.sh %s abc' % pr, 'queue-X-l9union.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8  l9union%s' % pr,
             'gatedr36 #int', 'l6vbc #int', 'xl6vbc #int', 'q.sh l4tl%sa x' % pr, 'q.sh l4tl%s' % pr, 'gs13lab %s' % pr,
             'q.sh cover%s1 aa%sbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' % (pr, pr), 'a\tb #%s' % pr, ' lead %s' % pr, 'q.sh  two  spaces %s ' % pr,
             'r.sh 0%s' % pr, 'q.sh #%s #%s' % (pr, r.choice(prs)), 'plain words only', 'queue-X-chatfull.sh ' + 'b' * 40, '']
    if r.random() < 0.85:
        env['SLOTPICK_TAGHINT'] = r.choice(hints)
    maybe(0.2, 'SLOTPICK_KIND', 'tests-lane', 'tests-lane', 'union', 'cover', '')
    maybe(0.1, 'SLOTPICK_JOB_MIN', '6', '15', '1', '0', 'x', '', '30')
    maybe(0.15, 'SLOTPICK_COLD_MIN', '0', '30', '5', 'x', '')
    maybe(0.15, 'SLOTPICK_COLD_MIN_WORKER_B', '0', '30', '7', 'x', '')
    maybe(0.08, 'SLOTPICK_HOT_MIN', '600', '10', '0', '1')
    maybe(0.08, 'SLOTPICK_HOT_LOAD_X10', '13', '5', '1', '20', 'x')
    maybe(0.08, 'SLOTPICK_HOT_IOWAIT', '20', '1', '50', 'x', '5.5')
    maybe(0.1, 'SLOTPICK_STALE_MIN', '45', '200', '0', 'x', '10')
    maybe(0.6, 'SLOTPICK_HOST_GAP_S', '0', '0', '0', '0', '120', '60', '30', '10', '', 'x', '400')
    maybe(0.15, 'SLOTPICK_CHARGE_S', '300', '100', '0', '600', 'x', '')
    maybe(0.6, 'SLOTPICK_PICK_CHARGE', '0', '0', '0', '0', '10', '5', '2.5', '', 'x', '20', '0.5')
    maybe(0.1, 'SLOTPICK_GAP_FLOOR_LOAD', '48', '0', '100', '20.5', 'x')
    maybe(0.1, 'SLOTPICK_HOST_GAP_LOW_S', '20', '0', '200', '5', 'x')
    maybe(0.05, 'SLOTPICK_I3_DBCAP', '2', '0', 'x', '12')
    maybe(0.03, 'PGAPMID', '30', '5')                                   # an exported name the bash picker never initialises
    # ---- control files --------------------------------------------------------------------------------------
    if r.random() < 0.03:
        w(os.path.join(d, 'SLOTPICK-PAUSE'), r.choice(['disk 91% on worker_a\n', '', 'x' * 300 + '\n', 'two\nlines\n']))
    if r.random() < 0.08:
        w(os.path.join(d, 'SLOTPICK-AVOID'), r.choice(['worker_a\n', 'worker_b\n', 'worker_a\nworker_b\n', 'worker_c\n', 'worker_a \n', '# note\nworker_b', '\n']))
    if r.random() < 0.08:
        w(os.path.join(d, 'SLOTPICK-AVOID-DB'), r.choice(['worker_a\n', 'worker_b\n', 'junk\n', 'worker_b']))
    if r.random() < 0.1:
        for i in range(r.randint(0, 2)):
            w(os.path.join(d, 'SLOTPICK-AVOID-DB.d', r.choice(['rampg-worker_a', 'rampg-worker_b', 'z', '.hidden'])),
              r.choice(['worker_a\n', 'worker_b\n', 'worker_b', '']))
        os.makedirs(os.path.join(d, 'SLOTPICK-AVOID-DB.d'), exist_ok=True)
    if r.random() < 0.12:
        w(os.path.join(d, 'SLOT-EXCLUSIVE'), ''.join(r.choice(['%s gate-x owner alone\n' % r.choice(allused), '# comment\n', '\n', '  %s\n' % r.choice(allused)])
                                                     for _ in range(r.randint(1, 3))))
    if lh_text is not None:
        w(os.path.join(d, 'LOAD-HOLD'), lh_text)
    if r.random() < 0.2:
        w(os.path.join(d, 'TL-CAP'), r.choice(['0\n', '1\n', '2\n', '3\n', 'x\n', '# c\n2\n', '']))
    if r.random() < 0.3:
        lines = []
        lines.append(r.choice(['gap 60', 'gap 30', 'gap 20', 'gap 10', 'gap 120', 'gap 500', 'gap x', 'gap', '# gap 60', 'gap 60 note']))
        if r.random() < 0.5:
            lines.append(r.choice(['above 70', 'above 20', 'above 85.5', 'above x']))
        if r.random() < 0.5:
            lines.append(r.choice(['revert-over 85', 'revert-over 30', 'revert-over 100', 'revert-over x', 'revert-over 60.5']))
        r.shuffle(lines)
        w(os.path.join(d, 'PICK-GAP'), '\n'.join(lines) + r.choice(['\n', '\n', '']))
    if r.random() < 0.4:
        lines = []
        for _ in range(r.randint(0, 5)):
            lines.append(r.choice(['3 cover', '1.5 l9union', '2 #85563', '4 kind:tests-lane', '6 check-tests-lane', '0 [[:space:]]x[[:space:]]', '2 cover[0-9]+ # the cover rows',
                                   '# comment line', '', '7', 'x cover', '5 gs13lab|l6vb', '1 ^ q\\.sh', '9 (unclosed', '2.5 .', '8 \tcover  ', '3 a{2,1}', '0.5 #int']))
        if r.random() < 0.5:
            lines.append(r.choice(['revert-over 85', 'revert-over 30', 'revert-over x', 'revert-over 99.5', 'revert-over 85 # note']))
        r.shuffle(lines)
        w(os.path.join(d, 'PICK-CHARGE-BY-KIND'), '\n'.join(lines) + r.choice(['\n', '\n', '\n', '']))
    if r.random() < 0.25:
        w(os.path.join(d, 'PICK-LOAD-WEIGHT'), r.choice(['10\n', '5\n', '0\n', '25.5\n', 'x\n', '10 gs13lab\n', '5 cover|l9union\n', '# c\n10\n', '10 (bad\n', '']))
    if r.random() < 0.35:
        w(os.path.join(d, 'PRIO-PRS.txt'), r.choice(['# PRIO-PRS.txt\n85563 XO release 34 gate\n', '555\n111\n', 'x\n', '', '15564', '# 85563\n']))
    if r.random() < 0.05:
        w(os.path.join(d, 'SLOTPICK-I3-DBCAP'), r.choice(['3\n', '0\n', 'cap 1 2\n', '']))
    # ---- ledger history -------------------------------------------------------------------------------------
    if r.random() < 0.85:
        lines = []
        n = r.choice([0, 1, 2, 3, 5, 8, 12, 20, 40]) if r.random() < 0.93 else r.choice([r.randint(590, 640), 596, 597, 598, 599, 600, 601])
        for _ in range(n):
            age = r.choice([0, 1, 5, 9, 10, 11, 19, 20, 21, 25, 29, 30, 31, 59, 60, 61, 85, 89, 90, 91, 95, 99, 100, 101, 110, 119, 120, 121, 130, 170, 200, 250, 280,
                            299, 300, 301, 399, 400, 401, 599, 600, 601, 700])
            slot = r.choice(allused) if r.random() < 0.75 else r.choice(I1 + I2)
            t = now - age
            k = r.random()
            if k < 0.6:
                lines.append('%s %d' % (slot, t))
            elif k < 0.8:
                chg = r.choice(['3', '1.5', '0', '10', '2.25', '', 'abc', '1e1', '4 extra'])
                lines.append('# %d CHARGE %s %s' % (t, slot, chg))
                if r.random() < 0.9:
                    lines.append('%s %d' % (slot, t))
            elif k < 0.9:
                lines.append('# %d %s (score 0 min) [load5 worker_a=1.0 worker_b=1.0 hold 90] of queue/deps %s=0/0' % (t, slot, slot))
            else:
                lines.append(r.choice(['# %d HOLD: PACE: worker_a(1 start(s) in the last 120s): no start anywhere (exit 4; retry next round)' % t, '',
                                       '%s abc' % slot, '%s.0 %d' % (slot, t), '0%s %d' % (slot, t), '3b %d' % t, 'zz %d' % t, '%s %d extra words' % (slot, t),
                                       '%s' % slot, '# 1 comment', '%s %d.5' % (slot, t), '  %s   %d  ' % (slot, t)]))
        w(os.path.join(d, 'ledger'), '\n'.join(lines) + ('\n' if lines and r.random() < 0.97 else ''))
    # ---- ordered picker -------------------------------------------------------------------------------------
    if r.random() < 0.55:
        w(os.path.join(d, 'PICKER-ORDERED'), '')
        tags.append('ordered')
        if r.random() < 0.9:
            w(os.path.join(d, 'class-release.txt'), r.choice(['111\n', '111\ntag:gatedr36\n', '# c\n111 note\n85563\n', '0111\n', 'tag:\n', '111.0\n', '']))
        if r.random() < 0.9:
            w(os.path.join(d, 'class-members.txt'), r.choice(['222\n', '222\ntag:l6vb\n', '222\n555\n', 'tag:q.sh\n', '']))
        if r.random() < 0.9:
            w(os.path.join(d, 'class-onething.txt'), r.choice(['333\n', '333\ntag:gs13\n', '']))
        if r.random() < 0.5:
            upd = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - r.choice([60, 3600, 35 * 3600, 37 * 3600, 90 * 3600])))
            body = r.choice(['[{"number": %s, "isDraft": false, "updatedAt": "%s"}]' % (pr, upd),
                             '[{"number": 444, "isDraft": false, "updatedAt": "%s"}, {"number": %s, "isDraft": %s, "updatedAt": "%s"}]' % (upd, pr, r.choice(['true', 'false']), upd),
                             '[{"number": %s, "updatedAt": "%s"}]' % (pr, upd), '[{"number": %s, "isDraft": false}]' % pr, '{"number": %s}' % pr, 'not json', '[]',
                             '[{"number": "x", "isDraft": false, "updatedAt": "bad"}, {"number": %s, "isDraft": false, "updatedAt": "%s"}]' % (pr, upd)])
            p = os.path.join(d, 'c4.json')
            w(p, body)
            mt = now - r.choice([10, 600, 1790, 1810, 7200])
            os.utime(p, (mt, mt))
        maybe(0.1, 'SLOTPICK_CLASS4_MAX_AGE_S', '1800', '60', '100000', 'x')
        maybe(0.1, 'SLOTPICK_WAITER_STALE_S', '120', '10', '1000', 'x')
        maybe(0.1, 'SLOTPICK_AGE_UP_S', '10800', '100', '0', 'x')
        maybe(0.2, 'SLOTPICK_WAIT_LOG_S', '60', '0', '10', 'x', '100000')
        myid = None
        if r.random() < 0.5:
            myid = r.choice(['w1', 'me:row', 'k 7', '42', '42.0', 'a|b'])
            env['SLOTPICK_WAITER_ID'] = myid
        maybe(0.15, 'SLOTPICK_WAITER_PID', str(live_pid), DEAD_PID, 'x', '')
        if r.random() < 0.8:
            rows = []
            for i in range(r.choice([0, 1, 1, 2, 3, 5, 9])):
                wid = r.choice(['w%d' % i, 'o%d' % i, 'x #%s|%s' % (r.choice(prs), live_pid), 'u%d' % i, '42', '042'])
                cls = r.choice(['0', '1', '2', '3', '4', '5', '5', '5', '3', '4'])
                enq = now - r.choice([0, 5, 10, 60, 100, 300, 600, 10790, 10800, 10810, 20000])
                seen = now - r.choice([0, 0, 0, 1, 30, 119, 120, 121, 500])
                pid = r.choice([str(live_pid)] * 6 + [DEAD_PID, str(me_pid)])
                lw = r.choice(['0', '0', str(now - 5), str(now - 70)])
                hint = r.choice(['x #%s' % r.choice(prs), 'queue-X-l9union.sh 1 a', '', 'h with\tno'])
                rows.append('\t'.join((wid, cls, str(enq), str(seen), pid, lw, hint)))
            if myid is not None and r.random() < 0.6:
                rows.append('\t'.join((myid, r.choice(['5', '3', '1']), str(now - r.choice([1, 50, 400, 11000])), str(now - r.choice([0, 20, 130])),
                                       str(live_pid), r.choice(['0', str(now - 10), str(now - 61)]), 'old hint')))
            if r.random() < 0.35:                                      # the ageing bar, and a rival one class up
                ag = env.get('SLOTPICK_AGE_UP_S', '10800')
                ag = int(ag) if ag.isdigit() else 10800
                for j in range(r.randint(1, 3)):
                    rows.append('\t'.join(('g%d' % j, r.choice(['4', '5', '5']), str(now - ag + r.choice([-1, 0, 0, 1])), str(now), str(live_pid), '0', 'aged')))
                rows.append('\t'.join(('riv', r.choice(['3', '4', '4']), str(now - r.choice([5, 50, ag - 1 if ag > 1 else 1])), str(now), str(live_pid), '0', 'rival')))
                if myid is None and r.random() < 0.6:
                    myid = r.choice(['g0', 'riv'])
                    env['SLOTPICK_WAITER_ID'] = myid
            if r.random() < 0.12:
                rows.append(r.choice(['short\t5', 'lonely', '', 'j1\t5\t%d\t%d' % (now - 9, now), 'j2\tx\t1\t2\t3\t0\th', '\tlead\t5\t1\t2\t3',
                                      'j3\t5\t%d\t%d\t%s' % (now - 9, now, live_pid), 'j4\t2\t%d\t%d\t%s\t0\th\twith\ttabs' % (now - 99, now, live_pid),
                                      'j5\t5\t%d\tjunk\t%s\t0\th' % (now, live_pid)]))
            r.shuffle(rows)
            w(os.path.join(d, 'w.tsv'), '\n'.join(rows) + ('\n' if rows and r.random() < 0.95 else ''))
    # ---- focus scenarios: one rule's bar met exactly, with the state that makes the bar decide the answer ----------
    focus = r.choice([None] * 7 + ['gap-above', 'gap-revert', 'cbk-revert', 'wait-log', 'stale-holder', 'load-weight', 'waiter-stale', 'c4-age', 'hot-iowait',
                                   'cold', 'trim'] + (['trim-age'] * TRIM_AGE_WEIGHT) + (['led-open'] * LED_OPEN_WEIGHT))
    if focus:
        tags.append(focus)
        host = r.choice(['worker_a', 'worker_b'])
        slot = r.choice(used[host])

        def sethl(h, v, iow=2):
            w(os.path.join(d, 'fix', h, '.slotpick-hostload'), 'HOSTLOAD %s 96 %d %s\n' % (v, iow, v))

        def setlock(h, x, text):
            os.makedirs(os.path.join(d, 'fix', h, 'review_lane-' + x, 'remote-target-l6', 'debug', 'deps'), exist_ok=True)
            w(os.path.join(d, 'fix', h, 'locks', 'BUILD-VM-IN-USE-%s.lock' % x.upper()), text)

        for name in ('SLOTPICK-PAUSE', 'SLOTPICK-AVOID', 'SLOTPICK-AVOID-DB', 'SLOT-EXCLUSIVE', 'LOAD-HOLD', 'TL-CAP'):
            if os.path.exists(os.path.join(d, name)):
                os.remove(os.path.join(d, name))
        for name in ('SLOTPICK_HOLD_FALLBACK', 'SLOTPICK_HEAVY', 'SLOTPICK_GAP_FLOOR_LOAD', 'SLOTPICK_HOST_GAP_LOW_S', 'SLOTPICK_CHARGE_S', 'PGAPMID',
                     'SLOTPICK_HEAVY_SLOTS', 'SLOTPICK_HEAVY_OK', 'SLOTPICK_HOT_IOWAIT', 'SLOTPICK_HOT_LOAD_X10', 'SLOTPICK_STALE_MIN', 'SLOTPICK_JOB_MIN'):
            env.pop(name, None)
        for f2 in ('fail-worker_a', 'fail-worker_b'):
            if os.path.exists(os.path.join(d, 'fix', f2)):
                os.remove(os.path.join(d, 'fix', f2))
        args = [slot] if r.random() < 0.6 else []
        if focus in ('gap-above', 'gap-revert'):
            bar = r.choice(['70', '85.5', '60', '85'])
            other = r.choice(['', 'above 99\n', 'revert-over 99\n']) if focus == 'gap-above' else r.choice(['', 'above 99\n'])
            w(os.path.join(d, 'PICK-GAP'), 'gap %s\n%s %s\n%s' % (r.choice(['60', '30']), 'above' if focus == 'gap-above' else 'revert-over', bar, other))
            sethl(host, r.choice([bar, bar, '%.1f' % (float(bar) + 0.1), '%.1f' % (float(bar) - 0.1)]))
            env.pop('SLOTPICK_HOST_GAP_S', None)
            env['SLOTPICK_PICK_CHARGE'] = '0'
            with open(os.path.join(d, 'ledger'), 'a') as f:
                f.write('%s %d\n' % (slot, now - r.choice([61, 70, 100, 119])))
        elif focus == 'cbk-revert':
            bar = r.choice(['85', '60.5', '70'])
            w(os.path.join(d, 'PICK-CHARGE-BY-KIND'), '3 cover\n1 .\nrevert-over %s\n' % bar)
            sethl(host, r.choice([bar, bar, '%.1f' % (float(bar) + 0.1), '%.1f' % (float(bar) - 0.1)]))
        elif focus == 'wait-log' and os.path.exists(os.path.join(d, 'PICKER-ORDERED')):
            wl = r.choice(['60', '10'])
            env['SLOTPICK_WAIT_LOG_S'] = wl
            env['SLOTPICK_WAITER_ID'] = 'me9'
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0', SLOTPICK_WAITER_STALE_S='120')
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
            w(os.path.join(d, 'w.tsv'), '\t'.join(('hd', '0', str(now - 500), str(now), str(live_pid), '0', 'head')) + '\n' +
              '\t'.join(('me9', '5', str(now - 90), str(now - 3), str(live_pid), str(now - int(wl) + r.choice([-1, 0, 0, 1])), 'me')) + '\n')
        elif focus == 'waiter-stale' and os.path.exists(os.path.join(d, 'PICKER-ORDERED')):
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0', SLOTPICK_WAITER_ID='me9')
            env.pop('SLOTPICK_WAITER_STALE_S', None)
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
            w(os.path.join(d, 'w.tsv'), '\t'.join(('hd', '0', str(now - 500), str(now - r.choice([119, 120, 120, 121])), str(live_pid), '0', 'head')) + '\n')
        elif focus == 'stale-holder':
            ts = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - r.choice([44, 45, 45, 46]) * 60 - r.choice([0, 30])))
            setlock(host, slot, 'HOLDER {"id":"x","since_utc":"%s"}\n' % ts)
            oh = 'worker_b' if host == 'worker_a' else 'worker_a'
            setlock(oh, used[oh][0], 'HOLDER {}\nHOLDER {}\n')
            args = [slot, used[oh][0]]
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0')
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
        elif focus == 'load-weight':
            p_ = r.choice(['10', '5', '12.5'])
            w(os.path.join(d, 'PICK-LOAD-WEIGHT'), p_ + '\n')
            base_l = r.choice([30.0, 54.0])
            sethl('worker_a', '%.1f' % (base_l + float(p_) + r.choice([0, 0, 0.1, -0.1])))
            sethl('worker_b', '%.1f' % base_l)
            setlock('worker_b', used['worker_b'][0], 'HOLDER {}\n')
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0', SLOTPICK_HEAVY='1',
                       SLOTPICK_HEAVY_SLOTS='%s %s' % (used['worker_a'][0], used['worker_b'][0]), SLOTPICK_HEAVY_OK=' ')
            args = []
        elif focus == 'c4-age' and os.path.exists(os.path.join(d, 'PICKER-ORDERED')):
            upd = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - 3600))
            p4 = os.path.join(d, 'c4.json')
            w(p4, '[{"number": 444, "isDraft": false, "updatedAt": "%s"}]' % upd)
            mt = now - r.choice([1799, 1800, 1800, 1801])
            os.utime(p4, (mt, mt))
            env.pop('SLOTPICK_CLASS4_MAX_AGE_S', None)
            env.update(SLOTPICK_TAGHINT='x #444', SLOTPICK_WAITER_ID='me9', SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0')
            for cf in ('class-release.txt', 'class-members.txt', 'class-onething.txt'):
                w(os.path.join(d, cf), '111\n')
            w(os.path.join(d, 'w.tsv'), '\t'.join(('riv5', '5', str(now - 500), str(now), str(live_pid), '0', 'rival')) + '\n')
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
        elif focus == 'hot-iowait':
            sethl(host, '20.0', r.choice([19, 20, 20, 21]))
            oh = 'worker_b' if host == 'worker_a' else 'worker_a'
            sethl(oh, '20.0', 2)
            setlock(oh, used[oh][0], 'HOLDER {}\n')
            if os.path.exists(os.path.join(d, 'fix', host, 'locks', 'BUILD-VM-IN-USE-%s.lock' % slot.upper())):
                os.remove(os.path.join(d, 'fix', host, 'locks', 'BUILD-VM-IN-USE-%s.lock' % slot.upper()))
            args = [slot, used[oh][0]]
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0', SLOTPICK_DB='1')
        elif focus == 'cold':
            deps = os.path.join(d, 'fix', host, 'review_lane-' + slot, 'remote-target-l6', 'debug', 'deps')
            shutil.rmtree(deps, ignore_errors=True)
            os.makedirs(deps)
            for i in range(r.choice([999, 1000, 1000, 1001])):
                open(os.path.join(deps, 'f%d' % i), 'w').close()
            lockp = os.path.join(d, 'fix', host, 'locks', 'BUILD-VM-IN-USE-%s.lock' % slot.upper())
            if os.path.exists(lockp):
                os.remove(lockp)
            others = [x for x in used[host] if x != slot]
            if others:
                setlock(host, others[0], 'HOLDER {}\n')
                args = [slot, others[0]]
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0', SLOTPICK_COLD_MIN='30', SLOTPICK_COLD_MIN_WORKER_B='30')
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
        elif focus == 'trim':
            n = r.choice([595, 596, 597, 598, 599, 600, 601, 602])
            w(os.path.join(d, 'ledger'), ''.join('# %d old line %d\n' % (now - 5000, i) for i in range(n)))
            env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0')
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
        elif focus == 'led-open':
            # The picker appends each line it says to the ledger as it goes. On a ledger whose LAST LINE HAS NO FINAL NEWLINE
            # the first line said lands on the end of that line: a start there stops being a start for the pacing read
            # (its second field is no longer digits) and is compared as text by the scoring read. Three orders: a LOAD-HOLD
            # line said before the lock, a PACE line said between the pacing read and the score, nothing said before either.
            # Found 7 Dec by seed 91 scenario 278 (the engine counted a start the picker did not).
            other = 'worker_b' if host == 'worker_a' else 'worker_a'
            kind = r.choice(['loadhold-first', 'pace-first', 'nothing-first', 'revert-first', 'revert-first'])
            sethl(host, r.choice(['10.0', '47.9', '48.0', '60.0']))
            if kind == 'revert-first':
                # a pacing file sets itself aside (its revert-over bar is under this host's load): the GAP-REVERT or
                # CHARGE-REVERT line is said between the lock and the pacing read (seed 5, scenarios 28 and 175)
                sethl(host, '60.0')
                if r.random() < 0.5:
                    w(os.path.join(d, 'PICK-GAP'), 'gap 60\nrevert-over 30\n')
                else:
                    w(os.path.join(d, 'PICK-CHARGE-BY-KIND'), '3 cover\n1 .\nrevert-over 30\n')
            sethl(other, r.choice(['95.0', '90.1']) if kind == 'loadhold-first' else r.choice(['60.0', '10.0']))
            age = r.choice([5, 19, 20, 21, 60, 89, 90, 91, 119, 120, 121, 299, 300, 301])
            lines = ['# %d an old line' % (now - 500)]
            if kind == 'pace-first' and used[other]:
                lines.append('%s %d' % (r.choice(used[other]), now - 10))      # the other host is inside its gap: a PACE line is said
            last = r.choice(['%s %d' % (slot, now - age), '%s %d' % (slot, now - age), '# %d CHARGE %s 3\n%s %d' % (now - age, slot, slot, now - age),
                             '# %d CHARGE %s 3' % (now - age, slot), '# %d a comment as the open last line' % (now - age)])
            w(os.path.join(d, 'ledger'), '\n'.join(lines + [last]) + r.choice(['', '', '', '\n']))
            env.pop('SLOTPICK_HOST_GAP_S', None)
            env.pop('SLOTPICK_PICK_CHARGE', None)
            env['SLOTPICK_HOLD_OK'] = '1'
            args = r.choice([[], [slot], list(used[host]) + list(used[other])])
        elif focus == 'trim-age':
            # lane 6's age rule (7 Dec): lines either side of now - keep, lines with no epoch, odd second fields, a keep
            # setting that is valid, under the pacing window, not digits or with a leading zero, and the 20000-line backstop
            keep = r.choice([None, None, '1800', '600', '300', '299', '120', '0', 'x', '', '0900', '3600', '18000', '0700', '01000'])
            if keep is not None:
                env['SLOTPICK_LEDGER_KEEP_S'] = keep
            k = 1800 if keep in (None, 'x', '', '299', '120', '0') else int(keep.lstrip('0') or '0') if keep != '0900' else 900
            ages = [k - 2, k - 1, k, k + 1, k + 2, 0, 1, 299, 300, 301, 1799, 1800, 1801, 5000, 100000]
            if keep in ('0700', '01000'):     # the shell's arithmetic reads a leading zero as octal (0700 = 448 s, 01000 = 512 s): ages either side of both readings
                o = int(keep, 8)
                ages = [o - 1, o, o + 1, (o + k) // 2, k - 1, k, k + 1, 0, 1, 1801, 5000]
            lines = []
            for i in range(r.choice([5, 30, 120])):
                t = now - r.choice(ages)
                lines.append(r.choice(['# %d old line %d' % (t, i), 'e %d' % t, '# %d CHARGE e 5' % t, 'e\t%d' % t, '#  %d two spaces' % t, '# %d.0 a decimal' % t,
                                       '# 0%d a leading zero' % t, 'word', '', '# x no epoch here', '  e %d' % t, '# -%d negative' % t, '%d first field only' % t,
                                       '# %de3 an exponent' % (t // 1000), '# 99999999999999999999 a very large number']))
            big = r.random() < 0.15
            if big:
                lines = ['# %d filler %d' % (now - 10, i) for i in range(r.choice([19990, 19999, 20000, 20001, 20040]))] + lines
            text = '\n'.join(lines) + r.choice(['\n', '\n', '\n', ''])
            w(os.path.join(d, 'ledger'), text)
            env.update(SLOTPICK_HOST_GAP_S=r.choice(['0', '0', '120', '400']), SLOTPICK_PICK_CHARGE='0')
            if r.random() < 0.3:
                env['SLOTPICK_CHARGE_S'] = r.choice(['300', '600', '2000', '100'])
            sethl('worker_a', '20.0')
            sethl('worker_b', '20.0')
    # ---- two more focus cases, drawn last so that every scenario above is unchanged by them ---------------------------
    focus2 = r.choice([None] * 9 + ['heavy-ok', 'tl-cap', 'gap-low']) if not focus else None
    if focus2:
        tags.append(focus2)
        for name in ('SLOTPICK-PAUSE', 'SLOTPICK-AVOID', 'SLOTPICK-AVOID-DB', 'SLOT-EXCLUSIVE', 'LOAD-HOLD', 'PICK-LOAD-WEIGHT', 'ledger'):
            if os.path.exists(os.path.join(d, name)):
                os.remove(os.path.join(d, name))
        for f2 in ('fail-worker_a', 'fail-worker_b'):
            if os.path.exists(os.path.join(d, 'fix', f2)):
                os.remove(os.path.join(d, 'fix', f2))
        a_, b_ = used['worker_a'][0], used['worker_b'][0]
        for h, x in (('worker_a', a_), ('worker_b', b_)):
            lockp = os.path.join(d, 'fix', h, 'locks', 'BUILD-VM-IN-USE-%s.lock' % x.upper())
            if os.path.exists(lockp):
                os.remove(lockp)
            os.makedirs(os.path.join(d, 'fix', h, 'review_lane-' + x, 'remote-target-l6', 'debug', 'deps'), exist_ok=True)
        env.update(SLOTPICK_HOST_GAP_S='0', SLOTPICK_PICK_CHARGE='0', SLOTPICK_COLD_MIN='0', SLOTPICK_COLD_MIN_WORKER_B='0')
        for name in ('SLOTPICK_HOLD_FALLBACK', 'SLOTPICK_JOB_MIN', 'SLOTPICK_HOT_IOWAIT', 'SLOTPICK_HOT_LOAD_X10'):
            env.pop(name, None)
        if focus2 == 'heavy-ok':
            # a reserved heavy slot on the busier host against a heavy-capable slot on the calmer one, both empty:
            # the heavy-capable slot's extra minute decides (1 against 0 + 1)
            hv, ok_ = (a_, b_) if r.random() < 0.5 else (b_, a_)
            w(os.path.join(d, 'fix', 'worker_a', '.slotpick-hostload'), 'HOSTLOAD %s 96 2 %s\n' % (('40.0', '40.0') if hv == a_ else ('30.0', '30.0')))
            w(os.path.join(d, 'fix', 'worker_b', '.slotpick-hostload'), 'HOSTLOAD %s 96 2 %s\n' % (('40.0', '40.0') if hv == b_ else ('30.0', '30.0')))
            env.update(SLOTPICK_HEAVY='1', SLOTPICK_HEAVY_SLOTS=hv, SLOTPICK_HEAVY_OK=ok_)
            env.pop('SLOTPICK_KIND', None)
            if os.path.exists(os.path.join(d, 'TL-CAP')):
                os.remove(os.path.join(d, 'TL-CAP'))
            args = []
        elif focus2 == 'gap-low':
            # rr/PICK-GAP's gap exactly at the low-load gap (the lowest value accepted), one under it, and at the default
            # (the first value refused), on a host above the floor whose last start is between the two gaps
            lo = r.choice(['20', '30'])
            env.update(SLOTPICK_HOST_GAP_LOW_S=lo, SLOTPICK_HEAVY='0')
            env.pop('SLOTPICK_HOST_GAP_S', None)
            env.pop('SLOTPICK_GAP_FLOOR_LOAD', None)
            env.pop('PGAPMID', None)
            env.pop('SLOTPICK_HEAVY_SLOTS', None)
            env.pop('SLOTPICK_HEAVY_OK', None)
            w(os.path.join(d, 'PICK-GAP'), 'gap %s\n' % r.choice([lo, lo, str(int(lo) - 1), '119', '120']))
            for name in ('PICK-CHARGE-BY-KIND', 'TL-CAP'):
                if os.path.exists(os.path.join(d, name)):
                    os.remove(os.path.join(d, name))
            w(os.path.join(d, 'fix', 'worker_a', '.slotpick-hostload'), 'HOSTLOAD 60.0 96 2 60.0\n')
            w(os.path.join(d, 'fix', 'worker_b', '.slotpick-hostload'), 'HOSTLOAD 60.0 96 2 60.0\n')
            w(os.path.join(d, 'ledger'), '%s %d\n%s %d\n' % (a_, now - r.choice([40, 100, 119]), b_, now - r.choice([40, 100, 119])))
            args = [a_, b_]
        else:
            # check-tests-lane rows resident exactly at the cap on one host, one under it on the other
            cap = r.choice([1, 2, 3])
            w(os.path.join(d, 'TL-CAP'), '%d\n' % cap)
            full = r.choice(['worker_a', 'worker_b', 'both'])
            for h in ('worker_a', 'worker_b'):
                n = cap if full in (h, 'both') else cap - 1
                w(os.path.join(d, 'fix', h, '.slotpick-hostload'), 'TLCOUNT %d\nHOSTLOAD 20.0 96 2 20.0\n' % n)
            env.update(SLOTPICK_KIND='tests-lane', SLOTPICK_HEAVY='0')
            env.pop('SLOTPICK_HEAVY_SLOTS', None)
            env.pop('SLOTPICK_HEAVY_OK', None)
            args = [a_, b_]
    return args, env, tags


def snapshot(d):
    """every file under d outside the stub hosts: path -> bytes."""
    out = {}
    for root, dirs, files in os.walk(d):
        rel = os.path.relpath(root, d)
        if rel == 'fix' or rel.startswith('fix' + os.sep) or rel.startswith('bin'):
            continue
        for name in dirs:
            out[os.path.join(rel, name) + '/'] = b''
        for name in files:
            if name in ('slotpick.sh', 'bh.sh', 'err', 'out'):
                continue
            with open(os.path.join(root, name), 'rb') as f:
                out[os.path.normpath(os.path.join(rel, name))] = f.read()
    return out


def run(script_dir, args, env, now, bindir, engine=None):
    e = {'PATH': bindir + ':/usr/bin:/bin', 'HOME': script_dir, 'LANG': os.environ.get('LANG', 'C.UTF-8'), 'FAKE_NOW': str(now),
         'SCHED_V3_TEST_NOW': str(now), 'SCHED_V3_ENGINE': engine or ENGINE,
         'SLOTPICK_BH': os.path.join(script_dir, 'bh.sh'), 'FIX': os.path.join(script_dir, 'fix'),
         'SLOTPICK_LEDGER': os.path.join(script_dir, 'ledger'), 'SLOTPICK_ORDERED_FLAG': os.path.join(script_dir, 'PICKER-ORDERED'),
         'SLOTPICK_WAITERS': os.path.join(script_dir, 'w.tsv'), 'SLOTPICK_CLASS_DIR': script_dir,
         'SLOTPICK_CLASS4_JSON': os.path.join(script_dir, 'c4.json'), 'SLOTPICK_PRIO_FILE': os.path.join(script_dir, 'PRIO-PRS.txt')}
    e.update(env)
    for k in ('SLOTPICK_LEDGER', 'SLOTPICK_BH'):
        assert e[k].startswith(script_dir + os.sep), k
    p = subprocess.run(['bash', os.path.join(script_dir, 'slotpick.sh')] + args, env=e, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=script_dir, timeout=120)
    return p.stdout, p.stderr, p.returncode


def main():
    ap = argparse.ArgumentParser(allow_abbrev=False)   # a shortened option is refused: --ref once ran as --ref-engine (7 Dec)
    ap.add_argument('--n', type=int, default=600)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--bash', default='/var/tmp/lane_six/stage-union0/slotpick.sh.new')
    ap.add_argument('--work', default=None)
    ap.add_argument('--engine', default=None, help='another pick.py (the mutation check uses this)')
    ap.add_argument('--ref-engine', default=None, help='the reference side is the shim with THIS pick.py instead of the bash picker')
    ap.add_argument('--keep', action='store_true', help='keep the state of diverging scenarios')
    ap.add_argument('--only', type=int, default=None, help='run one scenario number')
    ap.add_argument('--max-diverging', type=int, default=0, help='stop after this many divergences (0 = run them all)')
    ap.add_argument('--place', default=None, help='text of rr/SCHED-V3-PLACE to put on the ENGINE side only, e.g. "mode observe" '
                    '(normalisation 2: the engine setting that file aside, which the bash picker cannot do, is taken out of the comparison and counted)')
    ap.add_argument('--settings-both', action='store_true', help='with --ref-engine: put the --place, --head, --floor, --caphead, --next and --read files on BOTH sides (two engines under the same settings; normalisations 2 and 3 are then not applied)')
    ap.add_argument('--read', default=None, help='text of rr/SCHED-V3-READ to put on the ENGINE side only, e.g. "mode lean" (normalisation 6: the per-slot count after each "/" in a pick line\'s "queue/deps" list is taken out of the comparison on both sides, and counted)')
    ap.add_argument('--head', default=None, help='text of rr/SCHED-V3-HEAD to put on the ENGINE side only, e.g. "mode observe"; in observe mode every answer must still equal the bash picker\'s')
    ap.add_argument('--floor', default=None, help='text of rr/SCHED-V3-FLOOR to put on the ENGINE side only, e.g. "mode observe"; in observe mode every answer must still equal the bash picker')
    ap.add_argument('--caphead', default=None, help='text of rr/SCHED-V3-CAPHEAD to put on the ENGINE side only, e.g. "mode observe"; in observe mode every answer must still equal the bash picker')
    ap.add_argument('--load1', default=None, help='text of rr/SCHED-V3-LOAD1 to put on the ENGINE side only, e.g. "mode observe"; in observe mode every answer must still equal the bash picker')
    ap.add_argument('--hintnum', default=None, help='text of rr/SCHED-V3-HINTNUM (engine side, or both with --settings-both)')
    ap.add_argument('--tlname', default=None, help='text of rr/SCHED-V3-TLNAME to put on the ENGINE side only, e.g. "mode observe"; in observe mode every answer must still equal the bash picker')
    ap.add_argument('--next', dest='nxt', default=None, help='text of rr/SCHED-V3-NEXT to put on the ENGINE side only, e.g. "mode observe"; in observe mode, and in on mode for callers that do not set SLOTPICK_FASTPOLL_OK, every answer must still equal the bash picker')
    ap.add_argument('--no-fastpoll', action='store_true', help='no scenario sets SLOTPICK_FASTPOLL_OK (as every live launcher before 8 Dec 2026): with rr/SCHED-V3-NEXT in on mode every answer must then still equal the bash picker')
    ap.add_argument('--placer', action='store_true', help="every call is made as lane 6's release placers make it: SLOTPICK_ORDERED_FLAG=/nonexistent (outside the ordered list even when rr/PICKER-ORDERED exists), SLOTPICK_HOLD_OK=1, SLOTPICK_DB 0 or 1, a '<tag> #<PR>' hint")
    ap.add_argument('--via-handover', default=None, metavar='PATCHED_PICKER', help='the engine side is THIS bash picker with the hand-over lines and rr/SCHED-V3-ON set (the engine deciding through the real hand-over lines, as it would live), not the test shim. The engine being set aside in any scenario is a divergence.')
    ap.add_argument('--led-open', type=int, default=0, metavar='W', help="add W entries of the 'led-open' focus to the focus draw: a ledger whose last line has no final newline, so the first line the call says lands on the end of it")
    ap.add_argument('--trim-age', type=int, default=0, metavar='W', help="add W entries of the 'trim-age' focus to the focus draw (lane 6's age-based ledger cut: lines either side of the keep, odd fields, keep settings, the 20000-line backstop); 0 = the scenarios of every earlier seed, unchanged")
    a = ap.parse_args()
    global ENGINE, TRIM_AGE_WEIGHT, LED_OPEN_WEIGHT
    TRIM_AGE_WEIGHT = a.trim_age
    LED_OPEN_WEIGHT = a.led_open
    if a.engine:
        ENGINE = os.path.abspath(a.engine)
    work = a.work or tempfile.mkdtemp(prefix='sched-diff.')
    os.makedirs(work, exist_ok=True)
    bindir = os.path.join(work, 'bin')
    w(os.path.join(bindir, 'date'), DATE)
    os.chmod(os.path.join(bindir, 'date'), 0o755)
    sleeper = subprocess.Popen(['sleep', '100000'])
    same = diff = dropped = 0
    kinds = {}
    stats = {}
    reasons = {}
    place_reverts = 0
    read_counts = 0
    handover_trips = 0
    overload_trips = 0
    diverging = []
    try:
        for i in ([a.only] if a.only is not None else range(a.n)):
            r = random.Random(a.seed * 1000003 + i)
            now = int(time.time())
            base = os.path.join(work, 's%05d' % i)
            shutil.rmtree(base, ignore_errors=True)
            st = os.path.join(base, 'state')
            os.makedirs(st)
            args, env, tags = gen(r, st, now, sleeper.pid, os.getpid())
            if a.no_fastpoll:                # every caller is one that does not ask for the fast-poll answer
                env.pop('SLOTPICK_FASTPOLL_OK', None)
            if a.placer:
                env.update(SLOTPICK_ORDERED_FLAG='/nonexistent', SLOTPICK_HOLD_OK='1', SLOTPICK_DB=r.choice(['0', '1']))
                if r.random() < 0.5:
                    env.update(SLOTPICK_TAGHINT=r.choice(['l5tl85915m #85915', 'l1t85836n #85836', 'l4ic85912 #85912']), SLOTPICK_KIND=r.choice(['tests-lane', '']))
                    env['SLOTPICK_KIND'] or env.pop('SLOTPICK_KIND')
                open(os.path.join(st, 'PICKER-ORDERED'), 'a').close()      # the flag file exists; the caller points past it
            res = {}
            for side, script in (('bash', SHIM if a.ref_engine else a.bash), ('v3', SHIM)):
                d = os.path.join(base, side)
                shutil.copytree(st, d, symlinks=True)
                shutil.copy(script, os.path.join(d, 'slotpick.sh'))
                if a.via_handover and side == 'v3':
                    shutil.copy(a.via_handover, os.path.join(d, 'slotpick.sh'))
                    w(os.path.join(d, 'SCHED-V3-TESTMODE'), '')          # lets the fixture name the engine file and the test clock
                    w(os.path.join(d, 'SCHED-V3-ON'), hashlib.sha256(open(ENGINE, 'rb').read()).hexdigest() + '\n')
                if a.place is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-PLACE'), a.place.replace('\\n', '\n') + '\n')
                if a.head is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-HEAD'), a.head.replace('\\n', '\n') + '\n')
                if a.floor is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-FLOOR'), a.floor.replace('\\n', '\n') + '\n')
                if a.caphead is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-CAPHEAD'), a.caphead.replace('\\n', '\n') + '\n')
                if a.hintnum is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-HINTNUM'), a.hintnum.replace('\\n', '\n') + '\n')
                if a.tlname is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-TLNAME'), a.tlname.replace('\\n', '\n') + '\n')
                if a.load1 is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-LOAD1'), a.load1.replace('\\n', '\n') + '\n')
                if a.nxt is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-NEXT'), a.nxt.replace('\\n', '\n') + '\n')
                if a.read is not None and (side == 'v3' or a.settings_both):
                    w(os.path.join(d, 'SCHED-V3-READ'), a.read.replace('\\n', '\n') + '\n')
                out, err, rc = run(d, args, env, now, bindir, os.path.abspath(a.ref_engine) if (a.ref_engine and side == 'bash') else None)
                if side == 'bash' or a.via_handover:     # via the hand-over lines the bash picker can run on the engine side too (after a step-aside)
                    kept = []
                    for ln in err.split(b'\n'):
                        if b'slotpick.sh: line ' in ln and not ln.startswith(b'slotpick: '):
                            dropped += 1
                            import re as _re
                            kind = _re.sub(rb'^.*slotpick\.sh: line [0-9]+: ', b'', ln)
                            kind = _re.sub(rb'[0-9]+', b'N', kind)[:90]
                            kinds[kind] = kinds.get(kind, 0) + 1
                        else:
                            kept.append(ln)
                    err = b'\n'.join(kept)
                res[side] = (out, rc, err, snapshot(d))
            b, v = res['bash'], res['v3']
            if a.read is not None and not a.settings_both:   # normalisation 6: the lean read prints 0 for the per-slot count; the settings file is on the engine side only
                                                             # (with --settings-both the file is on both sides and both print the same: nothing is normalised)
                def _nocount(blob):
                    return b''.join((re.sub(rb'(=[0-9?]+)/[0-9?]+', rb'\1/W', ln) if b'of queue/deps ' in ln else ln) for ln in blob.splitlines(True))
                b2 = (b[0], b[1], _nocount(b[2]), {k: (_nocount(val) if k == 'ledger' else val) for k, val in b[3].items()})
                v = (v[0], v[1], _nocount(v[2]), {k: (_nocount(val) if k == 'ledger' else val) for k, val in v[3].items() if k != 'SCHED-V3-READ'})
                if b2 != b:
                    read_counts += 1
                b = b2
            if a.head is not None and not a.settings_both:           # normalisation 3: the rule file exists on the engine side only
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-HEAD'})
            if a.floor is not None and not a.settings_both:          # the same for the floor's file
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-FLOOR'})
            if a.caphead is not None and not a.settings_both:        # and for the confined head's
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-CAPHEAD'})
            if a.hintnum is not None and not a.settings_both:        # and for the hint-number rule's
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-HINTNUM'})
            if a.tlname is not None and not a.settings_both:         # and for the named rows' file
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-TLNAME'})
            if a.load1 is not None and not a.settings_both:          # and for the 1-minute start's
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-LOAD1'})
            if a.nxt is not None and not a.settings_both:            # and for the next rows' file
                v = (v[0], v[1], v[2], {k: val for k, val in v[3].items() if k != 'SCHED-V3-NEXT'})
            if a.via_handover:               # normalisation 4: the two flag files exist on the engine side only; a trip stays visible
                vout, vrc, verr, vsnap = v
                fb = vsnap.get('sched-v3-fallback.log', b'')
                tripped = any(k.startswith('SCHED-V3-ON.tripped') for k in vsnap) or bool(fb)
                if tripped and b' reason=SCHED-V3 overload: ' in fb and fb.count(b'\n') == 1:
                    # normalisation 5, the ONE designed step-aside: a host over a pacing file's revert-over bar. The engine does
                    # not set a pacing file aside while it decides through the hand-over lines; it steps aside and the bash
                    # picker, answering the same call, does the revert (docs/SCHEDULER.md). Counted; the rest must be equal.
                    overload_trips += 1
                    verr = b'\n'.join(ln for ln in verr.split(b'\n') if b'SCHED-V3-TRIP: ' not in ln and not ln.startswith(b'SCHED-V3 overload: '))
                    # The trip line is taken out as the BYTES the picker's `say` wrote ("# <t> SCHED-V3-TRIP: ...\n"), not as
                    # a whole line: on a ledger whose last line has no final newline the say lands on the end of that line,
                    # and dropping the line dropped the start it carried (7 Dec: 44 of 200 open-ledger scenarios through
                    # the hand-over lines "differed" by that start alone; both sides had answered the same).
                    vsnap = {k: (re.sub(rb'# [0-9]+ SCHED-V3-TRIP: [^\n]*\n', b'', val) if k == 'ledger' else val)
                             for k, val in vsnap.items() if not k.startswith('SCHED-V3-ON.tripped') and k != 'sched-v3-fallback.log'}
                elif tripped:
                    handover_trips += 1
                v = (vout, vrc, verr, {k: val for k, val in vsnap.items() if k not in ('SCHED-V3-ON', 'SCHED-V3-TESTMODE')})
            if a.place is not None and not a.settings_both:          # normalisation 2
                vout, vrc, verr, vsnap = v
                if b'PLACE-REVERT' in verr or any(k.startswith('SCHED-V3-PLACE.reverted-') for k in vsnap):
                    place_reverts += 1
                verr = b'\n'.join(ln for ln in verr.split(b'\n') if b'PLACE-REVERT' not in ln)
                vsnap = {k: (b''.join(ln for ln in val.splitlines(True) if b'PLACE-REVERT' not in ln) if k == 'ledger' else val)
                         for k, val in vsnap.items() if not k.startswith('SCHED-V3-PLACE')}
                v = (vout, vrc, verr, vsnap)
            key = 'rc=%d %s' % (b[1], 'slot' if b[1] == 0 and b[0].strip() else (b[0].decode().strip() or 'none'))
            stats[key] = stats.get(key, 0) + 1
            import re as _re2
            for why in set(_re2.findall(rb'HOLD: ([A-Z][A-Z-]+)', b[2])):
                reasons[why.decode()] = reasons.get(why.decode(), 0) + 1
            if b == v:
                same += 1
                shutil.rmtree(base, ignore_errors=True)
            else:
                diff += 1
                what = []
                if b[0] != v[0]:
                    what.append('stdout %r vs %r' % (b[0], v[0]))
                if b[1] != v[1]:
                    what.append('rc %d vs %d' % (b[1], v[1]))
                if b[2] != v[2]:
                    bl, vl = b[2].split(b'\n'), v[2].split(b'\n')
                    for j in range(max(len(bl), len(vl))):
                        x = bl[j] if j < len(bl) else b'<none>'
                        y = vl[j] if j < len(vl) else b'<none>'
                        if x != y:
                            what.append('stderr line %d:\n      bash: %s\n      v3:   %s' % (j + 1, x.decode('utf-8', 'replace')[:300], y.decode('utf-8', 'replace')[:300]))
                            break
                for name in sorted(set(b[3]) | set(v[3])):
                    if b[3].get(name) != v[3].get(name):
                        x, y = b[3].get(name), v[3].get(name)
                        what.append('file %s: %s vs %s' % (name, 'absent' if x is None else '%d bytes' % len(x), 'absent' if y is None else '%d bytes' % len(y)))
                        if x is not None and y is not None:
                            xl, yl = x.split(b'\n'), y.split(b'\n')
                            for j in range(max(len(xl), len(yl))):
                                p = xl[j] if j < len(xl) else b'<none>'
                                q = yl[j] if j < len(yl) else b'<none>'
                                if p != q:
                                    what.append('      line %d bash: %s\n      line %d v3:   %s' % (j + 1, p.decode('utf-8', 'replace')[:300], j + 1, q.decode('utf-8', 'replace')[:300]))
                                    break
                diverging.append(i)
                print('DIVERGE scenario %d (seed %d) args=%r env=%r\n   %s' % (i, a.seed, args, env, '\n   '.join(what)))
                if not a.keep:
                    shutil.rmtree(base, ignore_errors=True)
                if a.max_diverging and diff >= a.max_diverging:
                    break
    finally:
        sleeper.kill()
    total = same + diff
    print('outcomes of the bash picker over the scenarios: %s' % ', '.join('%s: %d' % kv for kv in sorted(stats.items())))
    print('scenarios whose bash answer names a hold reason: %s' % (', '.join('%s: %d' % kv for kv in sorted(reasons.items())) or 'none'))
    if a.head is not None:
        print('engine side ran with rr/SCHED-V3-HEAD = %r' % a.head)
    if a.floor is not None:
        print('engine side ran with rr/SCHED-V3-FLOOR = %r' % a.floor)
    if a.caphead is not None:
        print('engine side ran with rr/SCHED-V3-CAPHEAD = %r' % a.caphead)
    if a.hintnum is not None:
        print('engine side ran with rr/SCHED-V3-HINTNUM = %r' % a.hintnum)
    if a.tlname is not None:
        print('engine side ran with rr/SCHED-V3-TLNAME = %r' % a.tlname)
    if a.load1 is not None:
        print('engine side ran with rr/SCHED-V3-LOAD1 = %r' % a.load1)
    if a.nxt is not None:
        print('engine side ran with rr/SCHED-V3-NEXT = %r' % a.nxt)
    if a.read is not None:
        print('engine side ran with rr/SCHED-V3-READ = %r; scenarios whose reference pick line carried a per-slot count that was taken out of the comparison (normalisation 6): %d' % (a.read, read_counts))
    if a.settings_both:
        print('the --place and --head files were on BOTH sides')
    if a.via_handover:
        print('engine side: the engine deciding through the hand-over lines of %s (%s); scenarios in which the engine was set aside for any other reason (each is a divergence): %d; scenarios in which it stepped aside by design for a host over a pacing file\'s revert bar and the bash picker answered (taken out, the rest compared): %d' % (os.path.basename(a.via_handover), hashlib.sha256(open(a.via_handover, 'rb').read()).hexdigest()[:12], handover_trips, overload_trips))
    if a.place is not None:
        print('engine side ran with rr/SCHED-V3-PLACE = %r; scenarios in which the engine set that file aside (taken out of the comparison): %d' % (a.place, place_reverts))
    print('bash error-report lines dropped from the comparison (normalisation 1): %d' % dropped)
    for k, n in sorted(kinds.items(), key=lambda kv: -kv[1]):
        print('    %4d x %s' % (n, k.decode('utf-8', 'replace')))
    print('DIFF-TEST seed=%d scenarios=%d equal=%d diverging=%d%s' % (a.seed, total, same, diff, (' ' + str(diverging[:40])) if diverging else ''))
    if not a.work and not (a.keep and diff):
        shutil.rmtree(work, ignore_errors=True)
    sys.exit(0 if diff == 0 and total > 0 else 1)


if __name__ == '__main__':
    main()
