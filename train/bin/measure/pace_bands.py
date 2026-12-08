#!/usr/bin/env python3
"""pace_bands.py <from> <to> [--mark "<from> <to> <label>" ...]: starts by the load band the host was in, and overload minutes.

For the interim pacing step of 7 Dec (rr/PICK-GAP: gap 60 between a 5-minute load of 48 and 60) and any later pacing
change. <from>/<to>: epochs or "YYYY-MM-DDTHH:MM:SSZ". From the store's per-minute host samples and row start times:
  per band of the host's 5-minute load: share of host-minutes, row starts, starts per host-minute, and how many of
  those host-minutes had a 1-minute load over 85 and over 96;
  overall: starts an hour, host-minutes over 96 on the 1-minute load (count and %), the highest 5-minute load, rows
  ended and reds per 100.
--mark names a window inside the range that is counted apart and named in the output (a rehearsal, an outside job on a
host). --json adds the figures as JSON. Read-only.
"""
import calendar
import collections
import json
import os
import sqlite3
import sys
import time

ORDER = ['under 48 (gap 20 s)', '48 to 60', '60 to 65', '65 to 75', '75 to 90', 'over 90']


def band(l5):
    return ORDER[0] if l5 < 48 else ORDER[1] if l5 <= 60 else ORDER[2] if l5 <= 65 else ORDER[3] if l5 <= 75 else ORDER[4] if l5 <= 90 else ORDER[5]


def epoch(s):
    return int(s) if s.isdigit() else calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def read(samples, starts, ended, a, b):
    """samples: (t, host, load1, load5); starts: (host, t); ended: (rc,). Pure. -> dict of figures."""
    mins, st, o85, o96 = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    at, top5 = {}, 0.0
    for t, h, l1, l5 in samples:
        if l5 is None:
            continue
        bd = band(l5)
        mins[bd] += 1
        at[(h, t // 60)] = bd
        top5 = max(top5, l5)
        if (l1 or 0) > 85:
            o85[bd] += 1
        if (l1 or 0) > 96:
            o96[bd] += 1
    lost = 0
    for h, t in starts:
        bd = at.get((h, t // 60)) or at.get((h, t // 60 - 1))
        if bd:
            st[bd] += 1
        else:
            lost += 1
    tot = sum(mins.values())
    def _red(steps):                 # red by STEP result: the launcher's exit code is 0 for most red rows (fixed here 8 Dec)
        try:
            return any(x and x[0] not in (0, '0') for x in json.loads(steps or '[]'))
        except (ValueError, TypeError, IndexError):
            return False
    red = sum(1 for (steps,) in ended if _red(steps))
    return {'hours': (b - a) / 3600.0, 'host_minutes': tot, 'starts': sum(st.values()) + lost, 'starts_unplaced': lost,
            'starts_per_hour': (sum(st.values()) + lost) / max(1e-9, (b - a) / 3600.0),
            'over96_minutes': sum(o96.values()), 'over96_pct': 100.0 * sum(o96.values()) / tot if tot else 0.0, 'max_load5': top5,
            'rows_ended': len(ended), 'red': red, 'red_per_100': 100.0 * red / len(ended) if ended else 0.0,
            'bands': {bd: {'share_pct': 100.0 * mins[bd] / tot if tot else 0.0, 'host_minutes': mins[bd], 'starts': st[bd],
                           'starts_per_host_minute': st[bd] / mins[bd] if mins[bd] else None, 'over85': o85[bd], 'over96': o96[bd]} for bd in ORDER}}


def fetch(c, a, b):
    samples = []
    for t, h, d in c.execute("select t, subject, data from events where kind='host.sample' and t >= ? and t < ? order by t", (a, b)):
        x = json.loads(d)
        samples.append((t, h, x.get('load1'), x.get('load5')))
    starts = c.execute("select host, started_at from rows where started_at >= ? and started_at < ? and host in ('worker_a','worker_b')", (a, b)).fetchall()
    ended = c.execute("select steps from rows where ended_at >= ? and ended_at < ? and state='ended'", (a, b)).fetchall()
    return samples, starts, ended


def show(name, r):
    z = lambda v, f: '-' if v is None else f % v
    print('%s: %.1f h, %d host-minutes; %d row starts (%.1f an hour); 1-minute load over 96 in %d host-minutes (%.1f%%); highest 5-minute load %.1f; %d rows ended, %d red (%.1f per 100)'
          % (name, r['hours'], r['host_minutes'], r['starts'], r['starts_per_hour'], r['over96_minutes'], r['over96_pct'], r['max_load5'], r['rows_ended'], r['red'], r['red_per_100']))
    for bd in ORDER:
        x = r['bands'][bd]
        if x['host_minutes']:
            print('   5-minute load %-20s %5.1f%% of host-minutes  %4d starts  %s per host-minute  (1-minute load over 85 in %d, over 96 in %d)'
                  % (bd, x['share_pct'], x['starts'], z(x['starts_per_host_minute'], '%.2f'), x['over85'], x['over96']))


def main(argv):
    args, marks, i = [], [], 1
    while i < len(argv):
        if argv[i] == '--mark':
            f = argv[i + 1].split(' ', 2)
            marks.append((epoch(f[0]), epoch(f[1]), f[2] if len(f) > 2 else 'marked'))
            i += 2
        elif argv[i].startswith('--'):
            i += 1
        else:
            args.append(argv[i])
            i += 1
    if len(args) != 2:
        print(__doc__)
        return 2
    a, b = epoch(args[0]), epoch(args[1])
    c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser(os.environ.get('TRAIN_STATE_DB', '~/train-v3/state.db')), uri=True)
    z = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
    out = {}
    out['whole'] = read(*fetch(c, a, b), a, b)
    show('%s to %s' % (z(a), z(b)), out['whole'])
    for ma, mb, label in marks:
        ma, mb = max(a, ma), min(b, mb)
        if mb > ma:
            out[label] = read(*fetch(c, ma, mb), ma, mb)
            show('  of which %s (%s to %s), counted apart' % (label, z(ma), z(mb)), out[label])
    if '--json' in argv:
        print(json.dumps(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
