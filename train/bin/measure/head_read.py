import sys, json, time, re, collections, os
now = time.time(); rows = []
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - 2500000)); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if (r.get('t') or 0) + 240 > now: rows.append(r)
heads = collections.Counter()
for r in rows:
    t = r.get('reason') or ''
    m = re.match(r'WAIT: head is (.{0,70}?)\s*\|?\d* \(class (\d), waiting (\d+)s\)', t)
    if m: heads[(m.group(1)[:60], m.group(2))] += 1
print('heads named in WAIT answers, last 4 min:')
for (h, c), n in heads.most_common(5): print('  %4d  class %s  %s' % (n, c, h))
hd = [r for r in rows if (r.get('head') or {}).get('head')]
if hd:
    h = hd[-1]['head']; print('head rule record, last:', json.dumps({k: (v if k != 'passed' else [p[1][:60] for p in v][:4]) for k, v in h.items()})[:600])
last = {}
for r in rows: last[r.get('hint', '')[:50]] = r
for k, r in list(last.items()):
    if 'TL-CAP' in (r.get('reason') or '') or 'check-tests-lane' in k:
        print(time.strftime('%H:%M:%SZ', time.gmtime(r['t'])), 'class', r.get('class'), 'rc', r.get('rc'), '|', k[:44], '|', (r.get('reason') or r.get('pace') or '')[:150])
