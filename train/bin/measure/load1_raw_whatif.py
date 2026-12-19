"""load1-raw-whatif.py <from UTC> <to UTC> [windows...]: read-only what-if for the 1-minute start rule from the RAW record,
for hours when the rule's own observe record does not exist yet. Sources: the engine's decision log (every start with its
host and hint; every pace hold with the 5-minute loads and which hosts the start gap shut), the live charge file (each
start's charge by its hint), and the load sampler's 1-minute readings (the newest at or before each decision, at most 60 s
old). For each window W: a host is OPEN under the rule when the gap does not shut it, its 5-minute load is at or under the
hold, and its 1-minute load + the charges of its starts in the last W seconds is at or under the hold.
It checks itself: with the 5-minute load and a 300 s window it must reproduce the record's own answer and charge figure.
It cannot show what extra starts would have done to the load afterwards."""
import calendar, collections, json, os, re, sys, time
ts = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ')); hm = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
t0, t1 = ts(sys.argv[1]), ts(sys.argv[2]); WINS = sys.argv[3:] or ['60', '90', '120', '180', '300']; HOLD = 90.0
LIVECHG = os.environ.get('LIVECHG') == '1'     # every pick charged by the LIVE charge file (the counterfactual 'last night's charges throughout')
def spec(w):
    """'120' = one window; 'L50:120' = 120 s while the host's 1-minute load is at or under 50, else 300 s. -> (level or None, short, long)"""
    if w.startswith('L'):
        a, b = w[1:].split(':'); return float(a), int(b), 300
    return None, int(w), int(w)
def win_for(w, a1):
    lv, sh, lg = spec(w)
    return sh if (lv is None or a1 <= lv) else lg
RR = '/var/tmp/example-lane/rr'
rules = []
try:   # rr/PICK-CHARGE-BY-KIND was retired (archived); without it every start takes the flat charge (20 Dec)
    _charge_lines = open(os.path.join(RR, 'PICK-CHARGE-BY-KIND'), errors='replace').read().splitlines()
except OSError:
    _charge_lines = []
for line in _charge_lines:
    f = line.split('#', 1)[0].split(None, 1)
    if len(f) == 2 and re.match(r'^\d+(\.\d+)?$', f[0]):
        rules.append((float(f[0]), re.compile(f[1].strip().replace('[[:space:]]', r'\s').replace('[0-9]*', r'\d*'))))
def charge(hint, kind):
    text = (hint or '') + ((' kind:' + kind) if kind else '')
    for c, rx in rules:
        if rx.search(text) or rx.search(' ' + text): return c
    return 10.0
FLAT0, FLAT1 = ts('2026-12-09T00:22:34Z'), ts('2026-12-09T00:45:40Z')
dec = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); start = max(0, fh.tell() - 250 * 1024 * 1024); fh.seek(start)
    if start: fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if t0 - 400 <= (r.get('t') or 0) < t1: dec.append(r)
is_start = lambda r: r.get('rc') == 0 and r.get('host') and (r.get('out') or '') not in ('', 'HOLD', 'HOLD-FASTPOLL', 'PAUSED')
picks = collections.defaultdict(list)
for r in dec:
    if is_start(r):
        # the pick's own charge: the record's figure when it has one (the charge file changed several times on 8 Dec), a
        # flat 10 while the file was withdrawn (00:22:34Z to 00:45:40Z on 9 Dec), else the live file's charge for its hint
        my = (r.get('place') or {}).get('my')
        if LIVECHG: my = charge(r.get('hint'), r.get('kind'))
        elif my is None: my = 10.0 if FLAT0 <= r['t'] < FLAT1 else charge(r.get('hint'), r.get('kind'))
        picks[r['host']].append((r['t'], float(my)))
samp = collections.defaultdict(list)
for l in open(os.path.expanduser('~/train-v3/load-spikes.log'), errors='replace'):
    p = l.split()
    if len(p) > 5 and p[2] == 'LOAD':
        try: t = ts(p[0])
        except ValueError: continue
        if t0 - 700 <= t < t1 + 700: samp[p[1]].append((t, float(p[3]), float(p[4])))
def load1(h, t):
    best = None
    for x in samp[h]:
        if x[0] <= t: best = x
        else: break
    return best[1] if best and t - best[0] <= 60 else None
def chg(h, t, w): return sum(c for pt, c in picks[h] if 0 < t - pt < w)
# runs over 96 from the sampler: consecutive readings over 96 spanning 60 s or more
runs = []
for h, rd in samp.items():
    cur = None
    for t, l1, l5 in rd:
        if l1 > 96: cur = [h, t, t, l1] if cur is None else [h, cur[1], t, max(cur[3], l1)]
        elif cur: runs.append(cur); cur = None
    if cur: runs.append(cur)
runs = [r for r in runs if r[2] - r[1] >= 30 and t0 - 300 <= r[1] < t1 + 300]
window = [r for r in dec if r['t'] >= t0]
gapshut = lambda r, h: bool(re.search(re.escape(h) + r'\(\d+ start\(s\) in the last', r.get('pace') or r.get('reason') or ''))
# self-check: the record's own charge figure against mine at 300 s
ok = tot = 0
for r in window:
    for h, c in (r.get('charged') or {}).items():
        tot += 1; ok += abs(chg(h, r['t'], 300) - c) < 0.01
print('window %s to %s: %d decisions, %d starts (worker_a %d, worker_b %d); self-check: my 300 s charge figure equals the record\'s in %d of %d host readings (%.0f%%)'
      % (sys.argv[1], sys.argv[2], len(window), sum(1 for r in window if is_start(r)), sum(1 for r in window if is_start(r) and r['host'] == 'worker_a'), sum(1 for r in window if is_start(r) and r['host'] == 'worker_b'), ok, tot, 100.0 * ok / max(1, tot)))
print('runs over 96 on consecutive sampler readings spanning 30 s or more, in or near the window: %s' % ([(r[0], hm(r[1]), hm(r[2]), '%d s' % (r[2] - r[1]), 'peak %.0f' % r[3]) for r in runs] or 'none'))
for w in WINS:
    c = collections.Counter(); mins = set(); l1s = []; held_before_run = collections.Counter(); before_run = collections.Counter()
    for r in window:
        loads = r.get('loads') or {}
        open1 = []
        for h, l5 in loads.items():
            a1 = load1(h, r['t'])
            if a1 is None or gapshut(r, h) or l5 > HOLD: continue
            if a1 + chg(h, r['t'], win_for(w, a1)) <= HOLD: open1.append((h, a1))
        if is_start(r):
            h = r['host']; mine = [x for x in open1 if x[0] == h]
            for run in runs:
                if run[0] == h and 0 <= run[1] - r['t'] <= 300 or (run[0] == h and run[1] <= r['t'] <= run[2]):
                    before_run[(h, hm(run[1]))] += 1
                    if not mine: held_before_run[(h, hm(run[1]))] += 1
            if mine: c['starts it would also have made there'] += 1
            elif open1: c['starts it would have sent to the other host'] += 1
            elif load1(h, r['t']) is None: c['starts with no 1-minute reading within 60 s (not judged)'] += 1
            else: c['starts it would have HELD'] += 1
        elif (r.get('reason') or '').startswith('HOLD: PACE') and r.get('waiters_ahead') == 0:
            if open1:
                c['head-of-queue pace holds it would have turned into a start'] += 1; mins.add(int(r['t'] // 60)); l1s.append(max(x[1] for x in open1))
            else: c['head-of-queue pace holds that stay holds'] += 1
    print('\nWINDOW %s%s:' % (w, ' (short window while the 1-minute load is at or under the level, else 300 s)' if w.startswith('L') else ' s'))
    for k, v in sorted(c.items(), key=lambda x: -x[1]): print('   %5d  %s' % (v, k))
    span = (t1 - t0) / 60.0
    print('          minutes with a held head it would have started: %d of %.0f%s' % (len(mins), span, ('; the open host\'s 1-minute load at those asks: lowest %.0f, median %.0f, highest %.0f' % (min(l1s), sorted(l1s)[len(l1s) // 2], max(l1s))) if l1s else ''))
    for k in sorted(before_run): print('          run on %s from %s: starts on that host in the 5 minutes before it or during it: %d; the rule would have held or moved %d of them' % (k[0], k[1], before_run[k], held_before_run[k]))
