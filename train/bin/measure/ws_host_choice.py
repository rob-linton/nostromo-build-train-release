"""ws-host-choice.py [hours]: read-only. For every whole-suite row start in the window (the engine's decision log; a
whole-suite row is one whose launch hint names check-tests-lane or a tl/tls tag): which host took it, how many whole-suite
rows each host was already running at that second, and what the OTHER host's state was in that decision: not read, over
the hold, pace-held (its start gap or its load plus charges), or open. The counts are rebuilt from the same starts and the
store's end times, so a whole-suite row whose hint does not name the script is missed (the cap's own count on the host
sees those; this cannot)."""
import calendar, collections, json, os, re, sqlite3, sys, time
hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0; now = time.time(); t0 = now - hours * 3600
TL = re.compile(r'check-tests-lane|\sl[0-9]tl[sg]?[0-9]'); hm = lambda t: time.strftime('%d %H:%M', time.gmtime(t))
dec = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); start = max(0, fh.tell() - 900 * 1024 * 1024); fh.seek(start)
    if start: fh.readline()
    for l in fh:
        if b'"rc": 0' not in l: continue
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('t', 0) >= t0 - 4 * 3600 and r.get('rc') == 0 and r.get('host') and TL.search(' ' + (r.get('hint') or '')): dec.append(r)
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True, timeout=30)
ends = collections.defaultdict(list)
for host, slot, st, en in c.execute("select host, slot, started_at, ended_at from rows where started_at > ? and host is not null", (t0 - 5 * 3600,)): ends[(host, slot)].append((st, en))
def end_of(r):
    best = None
    for st, en in ends.get((r['host'], r.get('slot')), []):
        if st is not None and abs(st - r['t']) <= 180 and (best is None or abs(st - r['t']) < abs(best[0] - r['t'])): best = (st, en)
    return (best[1] if best else None), best is not None
runs = []
for r in dec:
    en, found = end_of(r); runs.append((r['t'], en if en else (now if found else r['t'] + 100 * 60), r['host']))
def running(h, t): return sum(1 for a, b, hh in runs if hh == h and a < t and b > t)
other = {'worker_a': 'worker_b', 'worker_b': 'worker_a'}
c2 = collections.Counter(); rowsout = []
for r in dec:
    if r['t'] < t0: continue
    h, o = r['host'], other[r['host']]; loads = r.get('loads') or {}; pace = r.get('pace') or ''
    mine, theirs = running(h, r['t']), running(o, r['t'])
    if o not in loads: state = 'not read'
    elif loads[o] > 90: state = 'over the hold'
    elif re.search(re.escape(o) + r'\(', pace): state = 'pace-held'
    else: state = 'OPEN'
    rel = 'to the host with MORE whole-suite rows' if mine > theirs else 'to the host with FEWER' if mine < theirs else 'equal counts'
    c2[(state, rel)] += 1
    rowsout.append((r['t'], h, mine, theirs, state, loads.get(h), loads.get(o), (re.search(re.escape(o) + r'\(([^)]*)\)', pace) or [None, ''])[1][:70]))
n = len(rowsout)
print('%d whole-suite starts in the last %.0f h (worker_a %d, worker_b %d)' % (n, hours, sum(1 for x in rowsout if x[1] == 'worker_a'), sum(1 for x in rowsout if x[1] == 'worker_b')))
print('the other host at that second | where the row went, by whole-suite rows already running | starts')
for (state, rel), v in sorted(c2.items(), key=lambda x: (x[0][0] != 'OPEN', -x[1])): print('  %-14s | %-40s | %3d' % (state, rel, v))
more = [x for x in rowsout if x[2] > x[3]]
print('starts sent to the host that already ran MORE whole-suite rows: %d of %d; in %d of those the other host was open, in %d it was pace-held, in %d over the hold, in %d not read' % (len(more), n, sum(1 for x in more if x[4] == 'OPEN'), sum(1 for x in more if x[4] == 'pace-held'), sum(1 for x in more if x[4] == 'over the hold'), sum(1 for x in more if x[4] == 'not read')))
print('the last twelve such starts: time, host that took it (its count, the other host\'s count), the other host\'s state, loads (taker, other), what held the other')
for x in more[-12:]: print('   %s %s (%d, %d) | %-13s | %s, %s | %s' % (hm(x[0]), x[1], x[2], x[3], x[4], x[5], x[6], x[7]))
gap = [x[2] - x[3] for x in rowsout]
print('highest imbalance created by a start (taker count minus other count, before the start): %d; starts made onto a host already 2 or more ahead: %d' % (max(gap or [0]), sum(1 for g in gap if g >= 2)))
