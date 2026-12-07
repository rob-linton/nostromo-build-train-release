#!/usr/bin/env python3
"""parse-readback.py [picker]: how the picker reads train/patches/pick-gap-interim/PICK-GAP, at each band boundary.

A stub fixture per case in a temp folder (two stub hosts; worker_b over the load hold so only worker_a's slot e is in
play), one start on slot e N seconds ago, the charge set to 0 so only the gap decides. Prints the picker's answer with
the file present and absent. Nothing live is read but the picker file; nothing is written outside the temp folder.
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PICKER = sys.argv[1] if len(sys.argv) > 1 else '/var/tmp/example-lane/rr/slotpick.sh'
BH = '#!/bin/bash\nHOME=$FIX/$1 bash -c "$3"\n'


def case(load5, ago, with_file):
    d = tempfile.mkdtemp(prefix='pgrb-')
    for h, l in (('worker_a', load5), ('worker_b', '95.0')):
        os.makedirs(os.path.join(d, 'fix', h, 'locks'))
        open(os.path.join(d, 'fix', h, '.slotpick-hostload'), 'w').write('HOSTLOAD %s 96 2 %s\n' % (l, l))
    os.makedirs(os.path.join(d, 'fix', 'worker_a', 'review_lane-e', 'remote-target-l6', 'debug', 'deps'))
    open(os.path.join(d, 'bh.sh'), 'w').write(BH)
    open(os.path.join(d, 'slotpick.sh'), 'w').write(open(PICKER).read())
    open(os.path.join(d, 'ledger'), 'w').write('e %d\n' % (int(time.time()) - ago))
    if with_file:
        open(os.path.join(d, 'PICK-GAP'), 'w').write(open(os.path.join(HERE, 'PICK-GAP')).read())
    env = dict(os.environ, SLOTPICK_BH=os.path.join(d, 'bh.sh'), FIX=os.path.join(d, 'fix'), SLOTPICK_LEDGER=os.path.join(d, 'ledger'),
               SLOTPICK_ORDERED_FLAG=os.path.join(d, 'PICKER-ORDERED'), SLOTPICK_WAITERS=os.path.join(d, 'w.tsv'), SLOTPICK_CLASS_DIR=d,
               SLOTPICK_CLASS4_JSON=os.path.join(d, 'c4.json'), SLOTPICK_PRIO_FILE=os.path.join(d, 'PRIO-PRS.txt'),
               SLOTPICK_HOLD_OK='1', SLOTPICK_PICK_CHARGE='0')
    for k in ('SLOTPICK_HOST_GAP_S', 'SLOTPICK_GAP_FLOOR_LOAD', 'SLOTPICK_HOST_GAP_LOW_S'):
        env.pop(k, None)
    r = subprocess.run(['bash', os.path.join(d, 'slotpick.sh'), 'e'], capture_output=True, text=True, env=env, timeout=120)
    why = next((l.split('slotpick: ', 1)[1] for l in r.stderr.splitlines() if 'PACE' in l or 'GAP-REVERT' in l), '')
    aside = any(n.startswith('PICK-GAP.reverted') for n in os.listdir(d))
    return r.stdout.strip() or '(none)', why[:80], aside


print('picker %s; file: %s' % (PICKER, ' / '.join(l.strip() for l in open(os.path.join(HERE, 'PICK-GAP')) if l.strip() and not l.startswith('#'))))
print('%-7s %-14s %-22s %s' % ('load5', 'last start', 'without the file', 'with the file'))
bad = 0
for load5, ago, want in (('47.9', 30, 'e'), ('48.0', 30, 'HOLD'), ('48.0', 59, 'HOLD'), ('48.0', 61, 'e'), ('55.0', 61, 'e'), ('60.0', 61, 'e'),
                         ('60.1', 61, 'HOLD'), ('60.1', 121, 'e'), ('70.0', 110, 'HOLD'), ('88.0', 121, 'e'), ('88.1', 121, 'e')):
    a, wa, _ = case(load5, ago, False)
    b, wb, aside = case(load5, ago, True)
    ok = b == want
    bad += not ok
    print('%-7s %3d s ago      %-22s %-6s %s%s%s' % (load5, ago, a, b, wb, '  [file set aside]' if aside else '', '' if ok else '   <-- NOT as expected (%s)' % want))
print('PARSE-READBACK: %s' % ('as expected' if not bad else '%d case(s) not as expected' % bad))
sys.exit(1 if bad else 0)
