"""hold1-whatif.py <since UTC>: read-only what-if. Today a host takes a start when load5 + charges is at or under the hold (90).
What if the START decision read the 1-MINUTE load in its place (load1 + charges at or under the hold), keeping load5 only as a
ceiling (at or under 96)? From the engine's own record (each decision carries load1, load5 and charges per host)."""
import json, os, sys, time, calendar, collections
since = calendar.timegm(time.strptime(sys.argv[1], '%Y-%m-%dT%H:%M:%SZ')); HOLD = 90.0
dec = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - 60000000)); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if (r.get('t') or 0) >= since and (r.get('place') or {}).get('hosts'): dec.append(r)
def ok1(v, my): return v.get('load1') is not None and v['load1'] + v.get('charged', 0) + 0 <= HOLD and v['load5'] <= 96
def ok5(v, my): return v['load5'] + v.get('charged', 0) <= HOLD
c = collections.Counter(); freed = collections.Counter(); minutes = set(); held_starts = []
for r in dec:
    hs = r['place']['hosts']; my = r['place'].get('my', 10.0)
    start = r.get('rc') == 0 and (r.get('out') or '') not in ('HOLD', 'HOLD-FASTPOLL', 'PAUSED', '')
    reason = r.get('reason') or ''
    if start:
        v = hs.get(r.get('host'))
        if v is None: continue
        if ok1(v, my): c['starts: allowed under both'] += 1
        else:
            c['starts the 1-minute rule would have HELD (the host was rising)'] += 1; held_starts.append((r['t'], r['host'], v['load1'], v['load5']))
    elif 'PACE' in reason and 'over hold' in reason and r.get('waiters_ahead') == 0:
        can = [h for h, v in hs.items() if ok1(v, my) and not ok5(v, my)]
        if can:
            c['head-of-queue holds the 1-minute rule would have turned into a start'] += 1; minutes.add(int(r['t'] // 60))
            for h in can: freed[h] += 1
        else: c['head-of-queue load holds that stay holds'] += 1
span = (dec[-1]['t'] - dec[0]['t']) / 60.0 if dec else 0
print('window: %.0f min, %d decisions with host figures' % (span, len(dec)))
for k, v in c.most_common(): print('  %5d  %s' % (v, k))
print('  distinct minutes in which a held head could have started: %d of %.0f; by host: %s' % (len(minutes), span, dict(freed)))
for t, h, l1, l5 in held_starts[-8:]: print('     held start: %s %s load1 %.0f load5 %.0f' % (time.strftime('%H:%M:%SZ', time.gmtime(t)), h, l1, l5))
