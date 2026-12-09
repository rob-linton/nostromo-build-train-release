"""next-read.py <from UTC> [to UTC]: read-only. The next-rows rule (rr/SCHED-V3-NEXT) minute by minute, from the engine's
decision log: asks, starts, answers "ask again in 5 s" (HOLD-FASTPOLL), rows the rule told or would tell (its record on
each decision), how long a decision took (the watch's bars: median over 5 s, or 99% not inside 7 s), and how long after a
start the next row with a clear path asked (what the rule is meant to shorten). The last line sums the window."""
import calendar, collections, json, os, sys, time
ts = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ')); hm = lambda t: time.strftime('%H:%M', time.gmtime(t))
t0 = ts(sys.argv[1]); t1 = ts(sys.argv[2]) if len(sys.argv) > 2 else time.time(); dec = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); start = max(0, fh.tell() - 80 * 1024 * 1024); fh.seek(start)
    if start: fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if t0 <= r.get('t', 0) < t1: dec.append(r)
st = lambda r: r.get('rc') == 0 and r.get('host') and (r.get('out') or '') not in ('', 'HOLD', 'HOLD-FASTPOLL', 'PAUSED')
def pct(v, p): v = sorted(v); return v[min(len(v) - 1, int(len(v) * p))] if v else 0
def summary(rows, label):
    starts = [r for r in rows if st(r)]; first = []
    for a, b in zip(starts, starts[1:]):
        h = [r for r in rows if a['t'] < r['t'] <= b['t'] and r.get('waiters_ahead') == 0]
        if h: first.append(h[0]['t'] - a['t'])
    ms = [r.get('ms') or 0 for r in rows]; nx = [r['next'] for r in rows if r.get('next')]
    told = sum(1 for n in nx if n.get('would_fastpoll')); modes = collections.Counter(n.get('mode') for n in nx)
    print('%s asks %4d | starts %2d (i1 %d, i2 %d) | HOLD-FASTPOLL %3d | rule record: %s, would be or were told %3d | decision ms median %4d, 99%% %4d | start to next clear-path ask: median %s s | waiting behind: %s'
          % (label, len(rows), len(starts), sum(1 for r in starts if r['host'] == 'worker_a'), sum(1 for r in starts if r['host'] == 'worker_b'),
             sum(1 for r in rows if r.get('out') == 'HOLD-FASTPOLL'), dict(modes) or 'none', told, pct(ms, .5), pct(ms, .99),
             pct(first, .5) if first else '-', pct([r.get('waiters_behind') or 0 for r in starts], .5) if starts else '-'))
by = collections.defaultdict(list)
for r in dec: by[int(r['t'] // 60)].append(r)
for m in sorted(by): summary(by[m], hm(m * 60))
summary(dec, 'ALL  ')
span = (t1 - t0) / 60.0
print('window %.0f min: %.1f asks a minute, %.2f starts a minute' % (span, len(dec) / span, sum(1 for r in dec if st(r)) / span))
