#!/usr/bin/env python3
"""load1_whatif.py <since UTC> [until UTC] [--window S ...]: read-only. What the 1-minute start rule (rr/SCHED-V3-LOAD1,
docs/LOAD1-RULE.md) would have answered, from the engine's own decision record while the rule file is in observe.

Each decision that reached the pace step carries, for each host: the 1-minute and 5-minute loads, whether the start gap
shut it, and every start in the charge window as (age, charge). From those this prints, for the window the file names
and for any other window asked for:
  - starts the rule would have HELD (no host open under the rule), and starts it would have sent to the other host;
  - holds for pace that the rule would have turned into a start, with the minutes in which that happened;
  - for the starts it would have held: the 1-minute load of the host that took the start (how close to its cores).
It cannot show what the starts it adds would have done to the load afterwards: that is what the on-hour is for.
Times are 2026-12-09T01:00:00Z. The record is ~/train-v3/sched-decisions.jsonl (TRAIN_V3_STATE overrides the folder)."""
import calendar
import collections
import json
import os
import sys
import time


def ts(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def open_under(h, hold, window):
    """Is this host open under the rule with this window? -> (open?, effective load)"""
    base = h['load1'] if h.get('load1') is not None else h['load5']
    eff = base + sum(c for age, c in h.get('picks') or [] if age < window)
    return (not h.get('gap')) and eff <= hold, eff


def read(path, t0, t1):
    out = []
    with open(path, 'rb') as fh:
        fh.seek(0, 2)
        start = max(0, fh.tell() - 400 * 1024 * 1024)
        fh.seek(start)
        if start:
            fh.readline()           # a seek into the middle lands inside a line
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            t = r.get('t') or 0
            if t0 <= t < t1 and r.get('load1'):
                out.append(r)
    return out


def judge(recs, window=None):
    c = collections.Counter()
    mins, held = set(), []
    for r in recs:
        i = r['load1']
        w = window if window is not None else i['window']
        ok1 = [h for h, v in sorted(i['hosts'].items()) if open_under(v, i['hold'], w)[0]]
        ok5 = i['ok5']
        started = r.get('rc') == 0 and (r.get('out') or '') not in ('', 'HOLD', 'HOLD-FASTPOLL', 'PAUSED')
        if started:
            h = r.get('host')
            if h in ok1:
                c['starts the rule would also have made on that host'] += 1
            elif ok1:
                c['starts the rule would have sent to the other host'] += 1
            else:
                c['starts the rule would have HELD'] += 1
                v = i['hosts'].get(h) or {}
                held.append((r['t'], h, v.get('load1'), v.get('load5'), open_under(v, i['hold'], w)[1] if v else None))
        elif (r.get('reason') or '').startswith('HOLD: PACE'):
            if ok1 and not ok5:
                c['pace holds the rule would have turned into a start'] += 1
                mins.add(int(r['t'] // 60))
            else:
                c['pace holds that stay holds'] += 1
    return c, mins, held


def main(argv):
    a = [x for x in argv if not x.startswith('--')]
    wins = [int(argv[k + 1]) for k, x in enumerate(argv) if x == '--window']
    if not a:
        print(__doc__)
        return 2
    t0 = ts(a[0])
    t1 = ts(a[1]) if len(a) > 1 else time.time()
    path = os.path.join(os.environ.get('TRAIN_V3_STATE') or os.path.expanduser('~/train-v3'), 'sched-decisions.jsonl')
    recs = read(path, t0, t1)
    if not recs:
        print('no decision between those times carries the rule\'s record: is rr/SCHED-V3-LOAD1 in, and the pinned engine one that knows it?')
        return 1
    span = (recs[-1]['t'] - recs[0]['t']) / 60.0
    modes = collections.Counter(r['load1']['mode'] for r in recs)
    print('%d decisions with the rule\'s record over %.0f minutes (%s to %s); rule file mode: %s; window in the file: %s s; hold %s'
          % (len(recs), span, time.strftime('%H:%M:%SZ', time.gmtime(recs[0]['t'])), time.strftime('%H:%M:%SZ', time.gmtime(recs[-1]['t'])),
             dict(modes), sorted(set(r['load1']['window'] for r in recs)), sorted(set(r['load1']['hold'] for r in recs))))
    for w in [None] + wins:
        c, mins, held = judge(recs, w)
        print('\nwindow %s:' % ('as in the file' if w is None else '%d s' % w))
        for k, v in sorted(c.items(), key=lambda x: -x[1]):
            print('  %6d  %s' % (v, k))
        print('          minutes in which a pace hold would have become a start: %d of %.0f' % (len(mins), span))
        if held:
            l1 = sorted(x[2] for x in held if x[2] is not None)
            print('          the starts it would have held were made at a 1-minute load of: lowest %.0f, median %.0f, highest %.0f'
                  % (l1[0], l1[len(l1) // 2], l1[-1]) if l1 else '')
            for t, h, a1, a5, eff in held[-6:]:
                print('            %s %s load1 %s load5 %s, with charges %s' % (time.strftime('%H:%M:%SZ', time.gmtime(t)), h, a1, a5, None if eff is None else round(eff, 1)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
