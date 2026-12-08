#!/usr/bin/env python3
"""keptwt.py <from> <to> [slots]: rows that ENDED in a window, by row kind, on the trial slots against every other slot.

For the kept-worktree trial (train/patches/kept-wt/README.md) and for the clone move before it. <from> and <to> are
epochs or UTC times "YYYY-MM-DDTHH:MM:SSZ"; [slots] is "host:slot,host:slot" (default worker_a:f,worker_b:v).
A row's kind is its exact step list: the pure compile row, bin-target tests alone, the four-step lane row, the full
test-suite row; then every row pooled. Per group: rows, median and 90th percentile seconds, red rows and reds per 100.
Read-only on the store (~/train-v3/state.db). --json prints the figures as JSON as well.
"""
import calendar
import collections
import json
import os
import sqlite3
import sys
import time

KINDS = {('T:check-integration-targets-compile',): 'integration compile alone',
         ('T:check-bin-target-tests',): 'bin-target tests alone',
         ('T:check-tests-lane',): 'full test-suite row'}
FOUR = ('T:check-bin-target-tests', 'T:check-integration-targets-compile', 'T:check-consumer-workspaces-compile')


def kind(lab):
    if lab in KINDS:
        return KINDS[lab]
    if len(lab) == 4 and lab[:3] == FOUR:
        return 'four-step lane row'
    return None


def epoch(s):
    return int(s) if s.isdigit() else calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def stats(v):
    s = sorted(x[0] for x in v)
    red = sum(1 for x in v if x[1])          # x[1] is True when any STEP of the row ended non-zero (8 Dec: this counted the
                                               # launcher's exit code, which is 0 for most red rows; the other measures were fixed on 7 Dec)
    return {'rows': len(v), 'median_s': s[len(s) // 2], 'p90_s': s[min(len(s) - 1, int(len(s) * 0.9))], 'red': red,
            'red_per_100': round(100.0 * red / len(v), 1)}


def read(rows, trial):
    """rows: (steps json, secs, rc, host, slot). trial: set of (host, slot). Pure. -> {kind: {group: stats}}"""
    g = collections.defaultdict(list)
    for steps, secs, rc, host, slot in rows:
        if secs is None:
            continue
        try:
            st = json.loads(steps or '[]')
            lab = tuple(s[1] for s in st)
            rc = any(s[0] not in (0, '0') for s in st)      # red by STEP result, not by the launcher's exit code
        except (ValueError, IndexError, TypeError):
            continue
        grp = 'trial slots' if (host, slot) in trial else 'other slots'
        g[('every row', grp)].append((secs, rc))
        k = kind(lab)
        if k:
            g[(k, grp)].append((secs, rc))
    out = collections.defaultdict(dict)
    for (k, grp), v in g.items():
        out[k][grp] = stats(v)
    return dict(out)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__)
        return 2
    a, b = epoch(args[0]), epoch(args[1])
    trial = {tuple(x.split(':', 1)) for x in (args[2] if len(args) > 2 else 'worker_a:f,worker_b:v').split(',')}
    c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser(os.environ.get('TRAIN_STATE_DB', '~/train-v3/state.db')), uri=True)
    rows = c.execute("select steps, ended_at - started_at, rc, host, slot from rows where ended_at >= ? and ended_at < ? "
                     "and started_at is not null and state='ended'", (a, b)).fetchall()
    r = read(rows, trial)
    z = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
    print('rows ended %s to %s (%.1f h); trial slots %s' % (z(a), z(b), (b - a) / 3600.0, ' '.join(sorted('%s:%s' % x for x in trial))))
    for k in ('integration compile alone', 'bin-target tests alone', 'four-step lane row', 'full test-suite row', 'every row'):
        for grp in ('trial slots', 'other slots'):
            s = (r.get(k) or {}).get(grp)
            if s:
                print('  %-26s %-12s %5d rows  median %5d s  p90 %5d s  red %3d (%.1f per 100)' % (k, grp, s['rows'], s['median_s'], s['p90_s'], s['red'], s['red_per_100']))
            else:
                print('  %-26s %-12s     0 rows' % (k, grp))
    if '--json' in argv:
        print(json.dumps({'from': a, 'to': b, 'trial': sorted('%s:%s' % x for x in trial), 'kinds': r}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
