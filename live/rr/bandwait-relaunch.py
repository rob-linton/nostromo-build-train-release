#!/usr/bin/env python3
"""bandwait-relaunch.py <map-file> [--do]  (XO 3 Dec 03:0xZ, Captain): rows whose tests-lane runner sat in band-wait (one
band per host before the gaterow fix). For each tag: the gates still to run = its launch-record gate list minus the steps its
detached log already finished; stop the row (ec2-stop-started.sh) and relaunch those gates one row each at the same head
(queue-X-coversplit.sh, tag prefix kept). Dry run prints the plan only."""
import json, re, subprocess, sys
RR = '/var/tmp/example-lane/rr'
do = '--do' in sys.argv
NORELAUNCH = {'five8bfb-01b6f398-8', 'cbmain8bfb-01b6f398-m', 'cover15045gf384-76c480a2-3'}   # the last: duplicate of the moved -z copy
for line in open(sys.argv[1]):
    f = line.split()
    if len(f) < 3 or f[2] == 'NO-RECORD': continue
    tag = f[2]; d = json.load(open(f'{RR}/launch/{tag}.json'))
    a = d['args'].split(' ', 2); H, tp, gl = a[0], a[1], a[2].replace('\\ ', ' ').split() if len(a) > 2 else []
    out = subprocess.run(['timeout', '120', 'bash', f'{RR}/poll-detached.sh', tag, '600'], capture_output=True, text=True, cwd=RR).stdout
    if 'DETACHED-END' in out: print(f'SKIP {tag}: already ended'); continue
    done = set(re.findall(r'^== rc=\d+ T:(\S+)', out, re.M))
    lab = lambda g: (lambda b: b[:-3] if b.endswith('.sh') else b)(g.split('+')[0].split('/')[-1])
    rest = [g for g in gl if lab(g) not in done]
    pr = re.match(r'cover(\d+)', tp); P = pr.group(1) if pr else tp
    print(f"PLAN {tag} {H[:8]} done={sorted(done)} relaunch={len(rest)}: {' '.join(lab(g) for g in rest)}")
    if not do or not rest: continue
    if tag in NORELAUNCH: rest = []   # stop only (stale main baseline rows)
    s = subprocess.run(['bash', f'{RR}/ec2-stop-started.sh', tag, 'band-serialised, relaunched with own band (XO 3 Dec)'], capture_output=True, text=True, cwd=RR)
    print('  STOP', (s.stdout + s.stderr).strip().splitlines()[-1:] )
    if not rest: print('  STOP-ONLY (stale main 01b6f398 baseline, not relaunched)'); continue
    r = subprocess.run(['bash', f'{RR}/queue-X-coversplit.sh', P, H, ' '.join(rest), tp + 'r'], capture_output=True, text=True, cwd=RR)
    for l in r.stdout.splitlines(): print('  ' + l)
