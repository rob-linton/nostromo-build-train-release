"""guard-overload-replay.py [hours]: read-only. Every minute in which a host's 5-minute load was over 96 (the guard's
overload bar), from the sampler's lines, grouped into stretches; and for each stretch how many rows the ENGINE had started
on that host in the 300 s and in the 600 s before each such minute (the engine's decision log). For judging a guard that
sets the engine aside only for an overload the engine was adding to."""
import calendar, collections, json, os, re, sys, time
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 36.0; now = time.time(); t0 = now - hours * 3600
hm = lambda t: time.strftime('%d %H:%M:%SZ', time.gmtime(t))
samp = collections.defaultdict(list)
for l in open(os.path.expanduser('~/train-v3/load-spikes.log'), errors='replace'):
    p = l.split()
    if len(p) > 5 and p[2] == 'LOAD':
        try: t = calendar.timegm(time.strptime(p[0], '%Y-%m-%dT%H:%M:%SZ'))
        except ValueError: continue
        if t >= t0: samp[p[1]].append((t, float(p[3]), float(p[4]), ' du=' in l, int((re.search(r'n19=(\d+)', l) or [0, 0])[1])))
starts = collections.defaultdict(list)
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); start = max(0, fh.tell() - 1500 * 1024 * 1024); fh.seek(start)
    if start: fh.readline()
    for l in fh:
        if b'"rc": 0' not in l: continue
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('rc') == 0 and r.get('host') and r.get('t', 0) >= t0 - 700 and (r.get('out') or '') not in ('', 'HOLD', 'HOLD-FASTPOLL', 'PAUSED'): starts[r['host']].append(r['t'])
def n(h, t, w): return sum(1 for x in starts[h] if 0 <= t - x <= w)
print('stretches with a host\'s 5-MINUTE load over 96 (readings at most 90 s apart), last %.0f h:' % hours)
print('host | from, to | readings | peak 5-min load | engine starts on that host in the 300 s before a reading: lowest, highest | in the 600 s before: lowest, highest | note')
for h, rd in sorted(samp.items()):
    cur = []
    for x in rd + [(10 ** 12, 0, 0, False, 0)]:
        if x[2] > 96 and (not cur or x[0] - cur[-1][0] <= 90): cur.append(x)
        else:
            if cur:
                a = [n(h, y[0], 300) for y in cur]; b = [n(h, y[0], 600) for y in cur]
                note = 'the 9 Dec disk survey (du)' if any(y[3] for y in cur) else ('offload work niced' if max(y[4] for y in cur) >= 10 else '')
                print('  %s | %s to %s | %3d | %6.1f | %d, %d | %d, %d | %s' % (h, hm(cur[0][0]), hm(cur[-1][0])[3:], len(cur), max(y[2] for y in cur), min(a), max(a), min(b), max(b), note))
            cur = [x] if x[2] > 96 else []
