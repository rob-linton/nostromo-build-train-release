"""fill-read.py [minutes]: read-only. The Captain's order of 9 Dec 2026 09:46 AEDT ("do not pause them, do not throttle
them"): is any pacing setting leaving a slot empty while a row waits? One reading: slots and rows per host, rows
waiting with the picker's last answer to each, starts a minute, and every hold answered in the window by reason."""
import collections, importlib.util, json, os, re, sqlite3, sys, time
ST = os.path.expanduser('~/train-v3'); RR = '/var/tmp/example-lane/rr'
def _first_number(name, default):
    try:
        for line in open(os.path.join(RR, name), errors='replace'):
            f = line.split('#', 1)[0].split()
            if f: return f[0]
    except OSError: pass
    return default
CAP, HOLD = _first_number('TL-CAP', '5'), _first_number('LOAD-HOLD', '90')     # as the files stand now, not a fixed figure
mins = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
spec = importlib.util.spec_from_file_location('pick', '/home/reviewer/src/build-train/train/sched/pick.py')
pick = importlib.util.module_from_spec(spec); sys.dont_write_bytecode = True; spec.loader.exec_module(pick)
now = time.time(); f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t)) if t else '-'
c = sqlite3.connect('file:%s?mode=ro' % os.path.join(ST, 'state.db'), uri=True, timeout=30)
hosts = {h: (free, l5) for h, free, l5 in c.execute("select host, disk_free_gb, load5 from hosts")}
rows = c.execute("select host, slot, tag, kind, script from rows where state='running'").fetchall()
slots = {'worker_a': list(pick.I1), 'worker_b': list(pick.I2)}
print('READING at %s (window: the last %g minutes)' % (f(now), mins))
for h in ('worker_a', 'worker_b'):
    r = [x for x in rows if x[0] == h]
    used = {x[1] for x in r}
    ws = sum(1 for x in r if 'check-tests-lane' in (x[4] or '') or re.match(r'^l\d+tls', x[2]) or 'gf384' in x[2])
    print('  %s: %d slots, %d with a row, %d EMPTY; 5-minute load %.0f (hold %s); whole-suite rows %d of %s (this count can read one under the picker\'s own); free disk %.0f GB' % (h, len(slots[h]), len(used & set(slots[h])), len(set(slots[h]) - used), hosts[h][1], HOLD, ws, CAP, hosts[h][0]))
dec = []
with open(os.path.join(ST, 'sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - (40 << 20))); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if (r.get('t') or 0) >= now - mins * 60: dec.append(r)
st = [r for r in dec if r.get('rc') == 0 and (r.get('out') or '') not in ('HOLD', 'HOLD-FASTPOLL', 'PAUSED', '')]
ho = [r for r in dec if r not in st]
per = collections.Counter(r.get('host') for r in st)
print('  picker: %d asks; %d STARTS (%s) = %.1f a minute; %d asks answered hold or wait' % (len(dec), len(st), ', '.join('%s %d' % kv for kv in sorted(per.items())) or 'none', len(st) / mins, len(ho)))
def reason(r):
    t = r.get('reason') or r.get('out') or ''
    if 'PACE' in t:
        k = []
        if 'start(s) in the last' in t: k.append('start gap')
        if 'over hold' in t: k.append('load hold with charges')
        return 'PACE: ' + ' + '.join(k or ['other'])
    if 'TL-CAP' in t: return 'whole-suite cap of %s a host' % CAP
    if t.startswith('WAIT'): return 'WAIT: another row is ahead in the queue'
    if 'LOAD-HOLD' in t: return 'load hold (5-minute load over 90)'
    return re.sub(r'[0-9.]+', 'N', t[:50]) or 'other'
why = collections.Counter(reason(r) for r in ho)
for w, n in why.most_common(): print('      %5d  %s' % (n, w))
# rows waiting now, each with the picker's last answer
last = {}
for r in dec: last[r.get('hint', '')] = r
w = [l.rstrip('\n').split('\t') for l in open(os.path.join(RR, 'slotpick-waiters.tsv'), errors='replace') if l.strip()]
print('  rows waiting at the picker now: %d' % len(w))
byr = collections.Counter(); oldest = 0
for p in w:
    r = last.get(p[0]) or next((v for k, v in last.items() if k.split('|')[0].strip() == p[0].split('|')[0].strip()), None)
    byr[reason(r) if r else 'no answer in the window'] += 1
    try: oldest = max(oldest, now - int(p[2]))
    except (ValueError, IndexError): pass
for k, n in byr.most_common(): print('      %5d  last answer: %s' % (n, k))
if w: print('      oldest wait: %d s' % oldest)
# launchers upstream of the picker (lane 6's): autocover's wait and paused markers
L = os.path.join(RR, 'launch')
try:
    names = os.listdir(L)
    print('  autocover markers: wait %d, paused %d' % (sum(1 for n in names if n.startswith('.autocover-wait-')), sum(1 for n in names if n.startswith('.autocover-paused-'))))
except OSError: pass
gap = [r for r in ho if 'start gap' in reason(r)]
empties = {h: len(set(slots[h]) - {x[1] for x in rows if x[0] == h}) for h in slots}
print('  VERDICT: %s' % ('no row is waiting: no setting is leaving a slot empty at this reading' if not w else 'rows are waiting with %s empty slots; see the reasons above' % empties))
