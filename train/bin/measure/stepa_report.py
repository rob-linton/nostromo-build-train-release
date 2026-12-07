"""Step A report: the pacing measures since the charge file went in (or over the last N minutes before it). Read-only.
usage: stepa-report.py [minutes-back-if-file-absent=60]"""
import json, os, sys, time, collections, re, sqlite3
RR = '/var/tmp/example-lane/rr'; ST = os.path.expanduser('~/train-v3'); F = RR + '/PICK-CHARGE-BY-KIND'
now = time.time(); z = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
t_in = os.stat(F).st_mtime if os.path.exists(F) else None
t0 = t_in if t_in else now - 60 * float(sys.argv[1] if len(sys.argv) > 1 else 60)
print('clock %s | charge file: %s | window %s to now (%.0f min)' % (time.strftime('%FT%TZ', time.gmtime(now)), ('IN since ' + z(t_in)) if t_in else 'NOT IN', z(t0), (now - t0) / 60))
print('rr:', ' '.join(sorted(x for x in os.listdir(RR) if re.match(r'(SCHED-V3-ON|PICK-CHARGE-BY-KIND)', x) and 'reverted-202612' not in x and 'before-' not in x)), '| tripwire beat', (open(ST + '/charge-tripwire.beat').read().strip() if os.path.exists(ST + '/charge-tripwire.beat') else 'none'), 'age %.0f s' % (now - int(open(ST + '/charge-tripwire.beat').read().split()[0])))
# waiters
w = []
for ln in open(RR + '/slotpick-waiters.tsv', errors='replace'):
    f = ln.rstrip('\n').split('\t')
    if len(f) >= 3 and f[1].isdigit() and f[2].isdigit(): w.append((int(f[1]), now - int(f[2]), f[-1][:40] if f else ''))
cl = collections.Counter(c for c, _, _ in w)
print('WAITING at the picker: %d (by class %s); over 10 min: %d; over 3 h: %d; oldest %.0f min' % (len(w), dict(sorted(cl.items())), sum(a > 600 for _, a, _ in w), sum(a > 10800 for _, a, _ in w), max([a for _, a, _ in w] or [0]) / 60))
# decisions
rows = []
with open(ST + '/sched-decisions.jsonl', 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - (64 << 20))); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('t', 0) >= t0: rows.append(r)
mins = max(0.5, (now - t0) / 60); st = [r for r in rows if r.get('rc') == 0]
print('DECISIONS %d; STARTS %d (%.0f an hour) by host %s, by class %s' % (len(rows), len(st), 60 * len(st) / mins, dict(collections.Counter(r.get('host') for r in st)), dict(sorted(collections.Counter(r.get('class') for r in st).items()))))
pace = [r for r in rows if 'PACE' in (r.get('reason') or '')]
def parts(p):
    out = []
    for seg in re.split(r'\s(?=interim\d\()', p or ''):
        if not re.match(r'interim\d\(', seg): continue
        gap = 'start(s) in the last' in seg; over = 'over hold' in seg
        out.append('gap + over the hold' if gap and over else 'gap' if gap else 'over the hold' if over else 'other')
    return out
pc = collections.Counter(x for r in pace for x in parts(r.get('pace')))
tot = sum(pc.values()) or 1
print('PACING REFUSALS %d; per-host reasons: %s' % (len(pace), ', '.join('%s %d (%.0f%%)' % (k, v, 100 * v / tot) for k, v in pc.most_common())))
print('  refusal texts with a by-kind charge: %d; with the flat "pick(s) x 10": %d' % (sum('by kind' in (r.get('pace') or '') for r in pace), sum('pick(s) x 10' in (r.get('pace') or '') for r in pace)))
chg = collections.Counter()
for l in open(RR + '/slotpick-recent.txt', errors='replace'):
    p = l.split()
    if len(p) >= 5 and p[0] == '#' and p[2] == 'CHARGE' and p[1].isdigit() and int(p[1]) >= t0: chg[p[4]] += 1
print('  CHARGE lines in the ledger, by points: %s' % (dict(sorted(chg.items(), key=lambda kv: float(kv[0]) if kv[0].replace('.', '').isdigit() else 0)) or 'none'))
l5 = collections.defaultdict(list); l1 = collections.defaultdict(dict); res = collections.defaultdict(list)
r1 = collections.defaultdict(list)
for r in rows:
    for h, v in (r.get('loads') or {}).items(): l5[h].append(v)
    for h, v in (r.get('charged') or {}).items(): res[h].append(v)
    for h, v in (((r.get('place') or {}).get('hosts')) or {}).items():
        if isinstance(v.get('load1'), (int, float)): l1[h][r['t'] // 60] = max(l1[h].get(r['t'] // 60, 0), v['load1'])
        if isinstance(v.get('load1'), (int, float)): r1[h].append((r['t'], v['load1']))
for h in sorted(l5):
    a = sorted(l5[h]); q = sorted(res[h]) or [0]; over = sorted(m for m, v in l1[h].items() if v > 96)
    print('  %s: 5-minute load median %.1f, highest %.1f (watch at 80); 1-minute highest %.1f; minutes over 96: %d %s; points reserved median %.0f, highest %.0f' % (h, a[len(a) // 2], a[-1], max(l1[h].values() or [0]), len(over), [time.strftime('%H:%M', time.gmtime(m * 60)) for m in over][:8], q[len(q) // 2], q[-1]))
for h in sorted(r1):
    seen = []; lastv = None
    for t, v in r1[h]:
        if v != lastv: seen.append((t, v)); lastv = v          # one entry per new reading
    runs = []; a0 = b0 = None
    for t, v in seen:
        if v > 96: a0 = t if a0 is None else a0; b0 = t
        elif a0 is not None: runs.append((a0, b0)); a0 = None
    if a0 is not None: runs.append((a0, b0))
    print('  %s: engine readings of the 1-minute load: %d distinct, %d over 96; runs over 96: %s; longest %d s' % (h, len(seen), sum(v > 96 for _, v in seen), [(z(a), b - a) for a, b in runs][:6], max([b - a for a, b in runs] or [0])))
c = sqlite3.connect('file:' + ST + '/state.db?mode=ro', uri=True, timeout=30)
ended = c.execute("select tag, host, steps, rc, notrun from rows where ended_at is not null and cast(ended_at as integer) >= ?", (int(t0),)).fetchall()
red = []
for tag, host, steps, rc, nr in ended:
    try: bad = [s for s in json.loads(steps or '[]') if s and s[0] not in (0, '0')]
    except ValueError: bad = []
    if bad: red.append((tag, host, bad[:2]))
print('ROWS ENDED %d; RED BY STEP %d%s' % (len(ended), len(red), (': ' + '; '.join('%s on %s %s' % (t, h, json.dumps(b)[:90]) for t, h, b in red[:8])) if red else ''))
