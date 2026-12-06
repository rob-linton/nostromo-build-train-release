#!/usr/bin/env python3
"""qsplit.py: read-only split of the queued, unlaunched rows in the active postcut launchers (and waiting cover jobs) by PR state and
kind. A row line is a launcher call (rowsr|gate|rq|gated|chat|o=$(rowsr ...); its PR is the first numeric arg (0 = branch-only row),
its tag prefix the third arg (gated: gated<sfx>). A row counts as launched when its tag prefix appears in the launcher's .out."""
import json, re, subprocess, sys, time, glob, os
NOW = time.time()
M = {15764, 15759, 15772, 15706, 15839, 15717, 15836, 15690, 15776}
ONE = {14592, 15194, 15230, 15737, 15338, 15528, 15575, 15669, 15096, 15559, 15794, 15804, 15763, 15182, 15320, 15513, 15684, 15772, 15771, 15776}
op = {x['number']: x for x in json.load(open('/tmp/lane_six/open-prs.json'))}
units = subprocess.run(['systemctl', '--user', 'list-units', '--state=active', 'l6-postcut-rows-*', '--no-legend'], capture_output=True, text=True).stdout.split()
units = [u[len('l6-postcut-rows-'):-len('.service')] for u in units if u.startswith('l6-postcut-rows-')]
CALL = re.compile(r'^\s*(?:o[a-z]?=\$\()?(?:L6_[A-Z_]+=\S+\s+)*(rowsr|gate|rq|gated|chat)\s+(\S+)\s+(\S+)\s+(\S+)(?:\s+(\S+))?(?:\s+(\S+))?')
rows = []
for u in units:
    f = f'/tmp/lane_six/postcut-rows-{u}.sh'
    try: L = open(f).read().splitlines()[27:]
    except OSError: continue
    try: out = open(f'/tmp/lane_six/postcut-rows-{u}.out').read()
    except OSError: out = ''
    for l in L:
        m = CALL.match(l)
        if not m: continue
        kind, p = m.group(1), m.group(2)
        tag = ('gated' + (m.group(6) or '').strip('"\'')) if kind == 'gated' else m.group(4)
        if not re.fullmatch(r'[0-9]+', p): p = '?'
        if tag and (tag + '-') in out: continue
        if f'SKIP #{p} {tag}' in out: continue
        rows.append((u, p, kind, tag))
covers = []
for a in subprocess.run(['ps', '-eo', 'args'], capture_output=True, text=True).stdout.splitlines():
    m = re.match(r'bash /var/tmp/example-lane/rr/queue-X-coversplit\.sh (\d+) ', a)
    if m: covers.append(m.group(1))
def state(p):
    if p in ('?', '0'): return 'branch/unknown'
    x = op.get(int(p))
    if not x: return 'merged/closed'
    if x['isDraft']: return 'draft'
    age = NOW - time.mktime(time.strptime(x['updatedAt'], '%Y-%m-%dT%H:%M:%SZ')) + time.timezone * 0
    age = NOW - __import__('calendar').timegm(time.strptime(x['updatedAt'], '%Y-%m-%dT%H:%M:%SZ'))
    return 'ready<36h' if age <= 36 * 3600 else 'ready-older'
def kind(p, iscover):
    if p not in ('?', '0') and int(p) in M: return 'member'
    if iscover: return 'cover'
    if p not in ('?', '0') and int(p) in ONE: return 'one-thing'
    return 'other'
from collections import Counter
C = Counter(); closed = Counter()
for u, p, k, t in rows:
    s = state(p); C[(s, kind(p, False))] += 1
    if s == 'merged/closed': closed[(u, p, t)] += 1
for p in covers:
    C[(state(p), kind(p, True))] += 1
    if state(p) == 'merged/closed': closed[('cover', p, 'coversplit')] += 1
states = ['ready<36h', 'ready-older', 'draft', 'merged/closed', 'branch/unknown']
kinds = ['member', 'one-thing', 'cover', 'other']
print(f'rows unlaunched in {len(units)} launchers: {len(rows)}; waiting cover jobs: {len(covers)}')
print('state'.ljust(16) + ''.join(k.rjust(11) for k in kinds) + 'total'.rjust(8))
for s in states:
    print(s.ljust(16) + ''.join(str(C[(s, k)]).rjust(11) for k in kinds) + str(sum(C[(s, k)] for k in kinds)).rjust(8))
print('MERGED/CLOSED rows:', sorted(set((p) for (_, p, _) in closed)))
for (u, p, t), n in sorted(closed.items()): print('  ', u, p, t)
lk = []
for f in glob.glob('/var/tmp/example-lane/rr/launch/.autocover-*'):
    m = re.search(r'-(\d{5})(?:-|\.lock)', os.path.basename(f))
    if m and int(m.group(1)) not in op: lk.append(os.path.basename(f))
print('autocover files of merged/closed PRs:', len(lk), sorted(lk)[:20])
