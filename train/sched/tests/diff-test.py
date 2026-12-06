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


def gen(r, d, now, live_pid, me_pid):
    """Write one scenario's state under d; return (args, env additions, tags)."""
    env, tags = {}, []
    # ---- stub hosts ------------------------------------------------------------------------------------------
    used = {'worker_a': r.sample(I1, r.randint(1, 6)), 'worker_b': r.sample(I2, r.randint(1, 6))}
    loadmode = r.choice(['calm', 'calm', 'mid', 'mid', 'near', 'over1', 'over2', 'overboth', 'wide'])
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
        l5s = r.choice(['%.1f', '%.2f', '%.0f']) % l5
        l1 = r.choice([l5s, '%.1f' % r.uniform(0, 260)])
        iow = r.choice([0, 1, 2, 5, 19, 20, 25, 63])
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
            nd = r.choice([0, 0, 0, 3, 40, 1000, 1001])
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
                age = {'since-fresh': r.randint(0, 44), 'since-stale': r.randint(46, 400), 'since-future': -30, 'since-junk': 0}[k]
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
    maybe(0.45, 'SLOTPICK_HOST_GAP_S', '0', '0', '120', '60', '30', '10', '', 'x', '400')
    maybe(0.15, 'SLOTPICK_CHARGE_S', '300', '100', '0', '600', 'x', '')
    maybe(0.45, 'SLOTPICK_PICK_CHARGE', '0', '0', '10', '5', '2.5', '', 'x', '20', '0.5')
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
    if r.random() < 0.4:
        w(os.path.join(d, 'LOAD-HOLD'), r.choice(['90\n', '70\n', '40\n', '# hold\n90.5\n', 'junk\n', '0.5\n', '0\n', '120\n', '85 note\n', '', '60']))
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
        n = r.choice([0, 1, 2, 3, 5, 8, 12, 20, 40]) if r.random() < 0.95 else r.randint(590, 640)
        for _ in range(n):
            age = r.choice([0, 1, 5, 10, 19, 20, 21, 25, 30, 59, 60, 61, 89, 90, 91, 100, 119, 120, 121, 130, 170, 200, 250, 280, 299, 300, 301, 400, 700])
            slot = r.choice(allused + allused + I1 + I2)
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
            if r.random() < 0.12:
                rows.append(r.choice(['short\t5', 'lonely', '', 'j1\t5\t%d\t%d' % (now - 9, now), 'j2\tx\t1\t2\t3\t0\th', '\tlead\t5\t1\t2\t3',
                                      'j3\t5\t%d\t%d\t%s' % (now - 9, now, live_pid), 'j4\t2\t%d\t%d\t%s\t0\th\twith\ttabs' % (now - 99, now, live_pid),
                                      'j5\t5\t%d\tjunk\t%s\t0\th' % (now, live_pid)]))
            r.shuffle(rows)
            w(os.path.join(d, 'w.tsv'), '\n'.join(rows) + ('\n' if rows and r.random() < 0.95 else ''))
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


def run(script_dir, args, env, now, bindir):
    e = {'PATH': bindir + ':/usr/bin:/bin', 'HOME': script_dir, 'LANG': os.environ.get('LANG', 'C.UTF-8'), 'FAKE_NOW': str(now),
         'SCHED_V3_TEST_NOW': str(now), 'SCHED_V3_ENGINE': ENGINE,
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
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=600)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--bash', default='/var/tmp/lane_six/stage-union0/slotpick.sh.new')
    ap.add_argument('--work', default=None)
    ap.add_argument('--keep', action='store_true', help='keep the state of diverging scenarios')
    ap.add_argument('--only', type=int, default=None, help='run one scenario number')
    a = ap.parse_args()
    work = a.work or tempfile.mkdtemp(prefix='sched-diff.')
    os.makedirs(work, exist_ok=True)
    bindir = os.path.join(work, 'bin')
    w(os.path.join(bindir, 'date'), DATE)
    os.chmod(os.path.join(bindir, 'date'), 0o755)
    sleeper = subprocess.Popen(['sleep', '100000'])
    same = diff = dropped = 0
    stats = {}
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
            res = {}
            for side, script in (('bash', a.bash), ('v3', SHIM)):
                d = os.path.join(base, side)
                shutil.copytree(st, d, symlinks=True)
                shutil.copy(script, os.path.join(d, 'slotpick.sh'))
                out, err, rc = run(d, args, env, now, bindir)
                if side == 'bash':
                    kept = []
                    for ln in err.split(b'\n'):
                        if b'slotpick.sh: line ' in ln and not ln.startswith(b'slotpick: '):
                            dropped += 1
                        else:
                            kept.append(ln)
                    err = b'\n'.join(kept)
                res[side] = (out, rc, err, snapshot(d))
            b, v = res['bash'], res['v3']
            key = 'rc=%d %s' % (b[1], 'slot' if b[1] == 0 and b[0].strip() else (b[0].decode().strip() or 'none'))
            stats[key] = stats.get(key, 0) + 1
            if b == v:
                same += 1
                if not a.keep or True:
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
    finally:
        sleeper.kill()
    total = same + diff
    print('outcomes of the bash picker over the scenarios: %s' % ', '.join('%s: %d' % kv for kv in sorted(stats.items())))
    print('bash error-report lines dropped from the comparison (normalisation 1): %d' % dropped)
    print('DIFF-TEST seed=%d scenarios=%d equal=%d diverging=%d%s' % (a.seed, total, same, diff, (' ' + str(diverging[:40])) if diverging else ''))
    if not a.work and not (a.keep and diff):
        shutil.rmtree(work, ignore_errors=True)
    sys.exit(0 if diff == 0 and total > 0 else 1)


if __name__ == '__main__':
    main()
