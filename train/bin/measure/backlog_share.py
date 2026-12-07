#!/usr/bin/env python3
"""backlog_share.py [hours]: how much of the build train the old-change backlog is using, against the operator's limit
of 7 Dec 2026 ("process the backlog on 10% of the build train and 1 of the workers"). Read-only: the event store and
the picker's waiter file. The backlog is the set of change numbers in ~/train-v3/backlog-prs.txt (one a line).
Prints: the backlog's rows running now and waiting now, against all rows; its share of row time over the last hour and
the last [hours] (default 24), by the seconds each row actually ran inside the window; and its rows at each change's
newest commit seen in the store, by STEP result (a row with exit code 0 and a red step is red; a stopped row is not)."""
import collections
import json
import os
import re
import sqlite3
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
LIMIT = 10.0


def backlog(path=None):
    out = set()
    for ln in open(path or os.path.join(STATE, 'backlog-prs.txt'), errors='replace'):
        ln = ln.split('#', 1)[0].strip()
        if ln.isdigit():
            out.add(int(ln))
    return out


def overlap(s, e, a, b):
    """Pure. Seconds of [s, e) inside [a, b)."""
    return max(0, min(e, b) - max(s, a))


def share(rows, a, b, now, bl):
    """Pure. rows: [(pr, started, ended or None)] -> (backlog seconds, all seconds) run inside [a, b)."""
    x = y = 0
    for pr, s, e in rows:
        if s is None:
            continue
        d = overlap(s, e if e is not None else now, a, b)
        y += d
        if pr in bl:
            x += d
    return x, y


def result(steps, rc, notrun, ended):
    """Pure. -> 'running' | 'green' | 'red' | 'stopped' | 'ended, nothing recorded'."""
    if not ended:
        return 'running'
    if notrun:
        return 'stopped'
    try:
        st = json.loads(steps or '[]')
    except ValueError:
        st = []
    if any(s[0] != 0 for s in st):
        return 'red'
    if st:
        return 'green'
    return 'red' if rc not in (0, None) else 'ended, nothing recorded'


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
    bl = backlog()
    now = int(time.time())
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True)
    rows, detail = [], collections.defaultdict(list)
    for pr, s, e, state, rc, steps, notrun, sha8, tag in c.execute(
            "select pr, started_at, ended_at, state, rc, steps, notrun, sha8, tag from rows where coalesce(ended_at, ?) > ?", (now, now - int(hours * 3600) - 60)):
        try:
            n = int(pr)
        except (TypeError, ValueError):
            n = None
        s = int(s) if s else None
        e = int(e) if e else None
        rows.append((n, s, e))
        if n in bl:
            detail[n].append((s or 0, sha8, tag, result(steps, rc, notrun, e), state))
    run_all = sum(1 for n, s, e in rows if s and not e)
    run_bl = sum(1 for n, s, e in rows if s and not e and n in bl)
    wait_all = wait_bl = 0
    try:
        for ln in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace'):
            hint, rest = ln.split('|', 1)
            f = rest.rstrip('\n').split('\t')
            if now - int(f[3]) > 180:
                continue
            wait_all += 1
            m = re.search(r'#(\d+)', hint) or re.search(r'cover(\d{4,6})', hint)
            if m and int(m.group(1)) in bl:
                wait_bl += 1
    except (OSError, ValueError, IndexError):
        pass
    print('backlog share of the build train, read %s; the backlog set has %d changes; the operator\'s limit is %.0f%%' % (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now)), len(bl), LIMIT))
    print('  now: backlog rows running %d of %d (%.0f%%); backlog launches waiting for a slot %d of %d' % (run_bl, run_all, 100.0 * run_bl / run_all if run_all else 0, wait_bl, wait_all))
    for name, h in (('last hour', 1.0), ('last %g hours' % hours, hours)):
        x, y = share(rows, now - int(h * 3600), now, now, bl)
        pct = 100.0 * x / y if y else 0.0
        print('  %-14s backlog %.1f of %.1f row-hours = %.1f%%  %s' % (name + ':', x / 3600.0, y / 3600.0, pct, 'OVER THE LIMIT' if pct > LIMIT else 'within the limit'))
    res = collections.Counter()
    for n, v in sorted(detail.items()):
        newest = max(v)[1]
        for s, sha8, tag, r, state in v:
            if sha8 == newest:
                res[r] += 1
    print('  backlog rows at each change\'s newest commit in the store, by step result: %s; changes with any row in the window: %d of %d' % (dict(res) or 'none', len(detail), len(bl)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
