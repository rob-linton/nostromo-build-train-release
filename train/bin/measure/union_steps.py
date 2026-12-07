#!/usr/bin/env python3
"""union_steps.py: where a union row's seconds go (the observer's idea of 7 Dec 2026: are the three fixed steps, the
integration-targets compile and the consumer-workspaces compile and test, most of a union's time?). Read-only: it runs
a small reader at idle priority on each build host over the union row logs of the last 24 hours
(~/review_lane/detached/*union*.log) and prints one table.
Limit, stated in the output: union logs carry no seconds per step. The reader sums the times cargo itself prints
("Finished ... in", "test result ... finished in") inside each step; steps that print none (the three fixed steps, the
chat union) are the REMAINDER of the row's run, which also holds worktree set-up. So their figure is an upper bound."""
import base64
import json
import subprocess
import sys

HOSTS = ('worker_a', 'worker_b')
BH = '/var/tmp/lane-fleet/bh.sh'
FIXED = ('T:check-integration-targets-compile', 'T:check-consumer-workspaces-compile', 'T:check-consumer-workspaces-test')
HOST_READER = r'''
import glob, json, os, re, time
D = os.path.expanduser('~/review_lane/detached'); now = time.time(); out = []
FIN = re.compile(rb'Finished .*? in (?:(\d+)m )?([0-9.]+)s')
TR = re.compile(rb'test result: .*finished in ([0-9.]+)s')
STEP = re.compile(rb'^== rc=(-?\d+) (.*)$'); END = re.compile(rb'^REMOTE-RUN END rc=(-?\d+)(?: secs=(\d+))?')
for p in glob.glob(os.path.join(D, '*union*.log')):
    try:
        if now - os.path.getmtime(p) > 86400: continue
        data = open(p, 'rb').read()
    except OSError:
        continue
    steps = []; acc = 0.0; n_lines = 0; secs = None; rc = None
    for line in data.split(b'\n'):
        m = FIN.search(line)
        if m: acc += (int(m.group(1)) * 60 if m.group(1) else 0) + float(m.group(2)); n_lines += 1; continue
        m = TR.search(line)
        if m: acc += float(m.group(1)); n_lines += 1; continue
        m = STEP.match(line)
        if m: steps.append([m.group(2).decode('utf-8', 'replace')[:80], int(m.group(1)), round(acc, 1), n_lines]); acc = 0.0; n_lines = 0; continue
        m = END.match(line)
        if m: rc = int(m.group(1)); secs = int(m.group(2)) if m.group(2) else None
    if secs is not None: out.append({'tag': os.path.basename(p)[:-4], 'secs': secs, 'rc': rc, 'steps': steps})
print(json.dumps(out))
'''


def read_host(h):
    b = base64.b64encode(HOST_READER.encode()).decode()
    p = subprocess.run(['timeout', '90', 'bash', BH, h, 'run', 'echo %s | base64 -d | nice -n 19 python3 -' % b], capture_output=True, text=True)
    try:
        return [dict(r, host=h) for r in json.loads(p.stdout.strip().split('\n')[-1])]
    except (ValueError, IndexError):
        print('%s not read (rc %s)' % (h, p.returncode), file=sys.stderr)
        return []


def groups(rows):
    """Pure. -> [(name, rows)] by what the union runs."""
    has = lambda r, n: any(s[0] == n for s in r['steps'])
    fixed = lambda r: any(s[0] in FIXED for s in r['steps'])
    return [('Rust union with the workspace check', [r for r in rows if has(r, 'T:union-cargo-check-workspace')]),
            ('union with the fixed steps, no workspace check', [r for r in rows if fixed(r) and not has(r, 'T:union-cargo-check-workspace')]),
            ('chat union and others', [r for r in rows if not fixed(r) and not has(r, 'T:union-cargo-check-workspace')])]


def line(name, g):
    """Pure. -> one table line for a group."""
    med = lambda x: sorted(x)[len(x) // 2] if x else 0
    step = lambda r, n: next((s[2] for s in r['steps'] if s[0] == n), 0)
    tot = sum(r['secs'] for r in g)
    rest = [r['secs'] - sum(s[2] for s in r['steps']) for r in g]
    feat = [sum(s[2] for s in r['steps'] if s[0].startswith('T:union-feat') or s[0].startswith('T:union-check')) for r in g]
    return '%-48s %4d rows %5.1f row-hours | run median %5d s | workspace %4d | api %4d | feature and crate %4d | not printed (fixed steps + set-up) median %5d s, %3d%% of the group | reds %d' % (
        name, len(g), tot / 3600.0, med([r['secs'] for r in g]), med([step(r, 'T:union-cargo-check-workspace') for r in g]), med([step(r, 'T:union-cargo-check-api-apif') for r in g]),
        med(feat), med(rest), (100 * sum(rest) / tot) if tot else 0, sum(1 for r in g if r['rc'] != 0 or any(s[1] != 0 for s in r['steps'])))


def main():
    rows = []
    for h in HOSTS:
        rows += read_host(h)
    print('union rows ended in the last 24 h (by log time): %d, %.1f row-hours' % (len(rows), sum(r['secs'] for r in rows) / 3600.0))
    for name, g in groups(rows):
        if g:
            print(line(name, g))
    print('(no seconds per step in a union log: "not printed" is the run minus the times cargo prints, an upper bound for the fixed steps)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
