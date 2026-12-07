#!/usr/bin/env python3
"""place_bands.py [from [to]]: the placement rule in observe, by band of projected load (the observer's and XO's table,
7 Dec 2026). Times are UTC HH:MM[:SS] today or epochs; default: from the newest `place.sh observe` line in rr/CHANGES.md
to now. Read-only: the engine's decision log (lines carrying the rule's record) and the event store.
A call's band is the LOWEST projected load among the hosts it could use (the host the rule would look at first). For each
band: calls; calls the picker answered with a start; calls on which the rule would start at targets 80, 85 and 90; the
same counted as launches (a launcher counted once however often it asked); the highest 1-minute load and the highest
and median CPU pressure (60 s) seen on those calls; and, for the rows the picker DID start in the band, how many have
ended and how many ended red.
"Would start at target T" is recomputed from each host's record on the line: no start on that host inside the rule's
spacing, projected load + this row's charge at or under T, and the load hold not passed with the rule's charges. It
leaves out one refinement of the real rule (a busier host waits for a lighter host that is only inside its spacing), so
it can count slightly more starts than the rule would make; at target 80 the line's own "would" field is printed beside
it. It is a one-step figure: each call is judged against what really happened, the extra starts' own load is not
carried forward."""
import calendar
import collections
import json
import os
import re
import sqlite3
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
BANDS = [(0, 40), (40, 50), (50, 60), (60, 70), (70, 80), (80, 90), (90, 10 ** 6)]
TARGETS = (80.0, 85.0, 90.0)


def when(s):
    if s.isdigit() and len(s) >= 9:
        return int(s)
    p = [int(x) for x in s.split(':')]
    d = time.gmtime()
    return calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, p[0], p[1], p[2] if len(p) > 2 else 0))


def would(place, target):
    """Pure. -> the hosts that could take this call at `target`, from the rule's per-host record."""
    my = place.get('my') or 0.0
    out = []
    for h, v in (place.get('hosts') or {}).items():
        if v.get('recent') or v.get('over_hold'):
            continue
        if (v.get('pl') or 0.0) + my <= target:
            out.append(h)
    return out


def band_of(place):
    pls = [v.get('pl') for v in (place.get('hosts') or {}).values() if v.get('pl') is not None]
    if not pls:
        return None
    x = min(pls)
    return next(i for i, (lo, hi) in enumerate(BANDS) if lo <= x < hi)


def table(rows, ended):
    """Pure. rows: decision lines with a place record; ended: {(host, slot, minute of start): rc} for rows in the store."""
    out = []
    for i, (lo, hi) in enumerate(BANDS):
        w = [r for r in rows if band_of(r['place']) == i]
        if not w:
            out.append((lo, hi, None))
            continue
        picks = [r for r in w if r.get('rc') == 0]
        d = {'calls': len(w), 'picker': len(picks), 'launches': len({r.get('hint') for r in w}),
             'field80': sum(1 for r in w if r['place'].get('would') not in (None, 'HOLD')),
             'l1': max((v.get('load1') or 0.0) for r in w for v in (r['place'].get('hosts') or {}).values()),
             'psi': sorted(max((x[1] if x and len(x) > 1 and x[1] is not None else 0.0) for x in (r.get('psi') or {}).values()) for r in w if r.get('psi'))}
        for t in TARGETS:
            ws = [r for r in w if would(r['place'], t)]
            d['w%d' % t] = len(ws)
            d['l%d' % t] = len({r.get('hint') for r in ws})
        e = [ended.get((r.get('host'), r.get('out'), r['t'] // 60)) for r in picks]
        e = [x for x in e if x is not None]
        d['ended'] = len(e)
        d['red'] = sum(1 for x in e if x != 0)
        out.append((lo, hi, d))
    return out


def main():
    a = sys.argv[1:]
    if a:
        t0 = when(a[0])
    else:
        t0 = None
        for ln in open(os.path.join(RR, 'CHANGES.md'), errors='replace'):
            m = re.match(r'(?:- )?(\S+Z) .*SCHED-V3 PLACE OBSERVE', ln)
            if m:
                t0 = calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ'))
    t1 = when(a[1]) if len(a) > 1 else int(time.time())
    rows = []
    for l in open(os.path.join(STATE, 'sched-decisions.jsonl'), errors='replace'):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if t0 <= r.get('t', 0) < t1 and (r.get('place') or {}).get('hosts'):
            rows.append(r)
    c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True)
    ended = {}
    # red = a red STEP, or a non-zero exit code on a row that was not stopped as superseded (7 Dec: the exit code alone
    # called two full-suite rows with a red tests step green)
    for host, slot, s, e, rc, steps, notrun in c.execute("select host, slot, coalesce(queued_at, launched_at, started_at), ended_at, rc, steps, notrun from rows where coalesce(queued_at, launched_at, started_at)>=? and ended_at is not null", (t0 - 120,)):
        try:
            bad = any(x[0] != 0 for x in json.loads(steps or '[]'))
        except ValueError:
            bad = False
        red = 1 if (bad or (rc not in (0, None) and not notrun)) else 0
        for m in (s // 60 - 1, s // 60, s // 60 + 1):
            ended.setdefault((host, slot, m), red)
    f = lambda t: time.strftime('%d %b %H:%M:%SZ', time.gmtime(t))
    modes = collections.Counter(r['place'].get('mode') for r in rows)
    print('placement rule by band of projected load, %s to %s (%.1f h): %d decision lines carrying the rule (mode on the lines: %s); %d launchers; the picker started %d' % (
        f(t0), f(t1), (t1 - t0) / 3600.0, len(rows), dict(modes), len({r.get('hint') for r in rows}), sum(1 for r in rows if r.get('rc') == 0)))
    print('%-9s %7s %8s | %-28s | %-28s | %-28s | %9s %-13s | %s' % ('band', 'calls', 'picker', 'rule would start, target 80', 'target 85', 'target 90', 'top 1-min', 'pressure %', 'picker-started rows: ended, red'))
    for lo, hi, d in table(rows, ended):
        name = ('%d+' % lo) if hi > 1000 else '%d-%d' % (lo, hi)
        if d is None:
            print('%-9s %7s' % (name, 0))
            continue
        cell = lambda t: '%d calls, %d launches' % (d['w%d' % t], d['l%d' % t])
        ps = d['psi']
        print('%-9s %7d %8d | %-28s | %-28s | %-28s | %9.1f %-13s | %d, %d' % (name, d['calls'], d['picker'], cell(80.0) + ' (line: %d)' % d['field80'], cell(85.0), cell(90.0), d['l1'],
              ('med %.1f max %.1f' % (ps[len(ps) // 2], ps[-1])) if ps else '-', d['ended'], d['red']))
    print('(one-step figures: an upper bound, not a forecast; "line" is the count by the rule\'s own "would" field at its file\'s target)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
