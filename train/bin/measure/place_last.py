"""place-last.py [n] [since UTC]: read-only. The last n picker starts: where each went, what the placement rule (in observe) recorded
it would do, and each host's state as the engine saw it (projected load; admissible to the picker or not, and why not)."""
import json, os, sys, time, calendar, collections
n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
since = calendar.timegm(time.strptime(sys.argv[2], '%Y-%m-%dT%H:%M:%SZ')) if len(sys.argv) > 2 else 0
st = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - 12000000)); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('rc') == 0 and (r.get('out') or '') not in ('HOLD', 'HOLD-FASTPOLL', 'PAUSED', '') and (r.get('t') or 0) >= since: st.append(r)
st = st[-n:] if not since else st
c = collections.Counter(); moved = []
for r in st:
    pl = r.get('place') or {}; hs = pl.get('hosts') or {}; real = r.get('host'); w = pl.get('would')
    other = next((h for h in hs if h != real), None)
    adm = {h: bool(v.get('parity_cand')) for h, v in hs.items()}
    if len(hs) < 2: k = 'one host on offer'
    elif not adm.get(other): k = 'other host not admissible to the picker'
    elif hs[real]['pl'] - hs[other]['pl'] > pl.get('margin', 5.0): k = 'BOTH admissible, picker took the busier by more than the margin'
    elif hs[other]['pl'] - hs[real]['pl'] > pl.get('margin', 5.0): k = 'both admissible, picker took the lighter'
    else: k = 'both admissible, within the margin'
    c[(real, k)] += 1
    why = (hs.get(other) or {}).get('why', '')[:70] if other else ''
    print('%s -> %s | rule would: %-8s | projected %s | %s%s' % (time.strftime('%H:%M:%SZ', time.gmtime(r['t'])), real, w, ' '.join('%s %.0f' % (h[-1], v['pl']) for h, v in sorted(hs.items())), k, (' [' + why + ']') if 'not admissible' in k and why else ''))
print()
for (h, k), v in sorted(c.items()): print('%3d  to %s: %s' % (v, h, k))
print('starts by host:', dict(collections.Counter(r.get('host') for r in st)), '| rule would have: ', dict(collections.Counter((r.get('place') or {}).get('would') for r in st)))
