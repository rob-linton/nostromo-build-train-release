# Marks green->merge outliers: STACKED (base is another PR branch) or HELD (a *hold label was on at some point in [green, merge]).
import os  # g2m.py is read from this script's folder; the inputs from the current folder
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'g2m.py')).read().split("out=[]")[0])
TL = json.load(open('timeline.json')); HOLDS = {'train-hold', 'hold', 'gated-mod-hold', 'merge-only-hold'}
def held(n, g, m):
    nodes = sorted((x for x in TL.get(str(n), {}).get('timelineItems', {}).get('nodes', []) if x['__typename'] in ('LabeledEvent', 'UnlabeledEvent') and x['label']['name'] in HOLDS), key=lambda x: x['createdAt'])
    on = {}; spans = []
    for x in nodes:
        k, t = x['label']['name'], P(x['createdAt'])
        if x['__typename'] == 'LabeledEvent': on.setdefault(k, t)
        elif k in on: spans.append((on.pop(k), t, k))
    spans += [(s, m, k) for k, s in on.items()]
    return sorted({k for s, e, k in spans if s <= m and e >= g})
# HOLD-FILE periods for integration merges, from L9's /var/tmp/lane-nine/CHANGES.md (lines 745/771 and 813).
HOLD_FILE = [(P('2026-12-14T05:33:24Z'), P('2026-12-14T07:00:46Z'), 'HOLD-INT-ORDER#86447'),
             # watchdog ~/train-v3/ALERTS.jsonl 'HOLD-FILE HOLD-INTEGRATION' alert/clear ts (+-1 min detection lag)
             (P('2026-12-14T11:58:28Z'), P('2026-12-14T12:29:29Z'), 'HOLD-INTEGRATION(L9-PAUSE-16447)'),
             (P('2026-12-14T20:18:24Z'), P('2026-12-14T20:43:39Z'), 'HOLD-INTEGRATION(L6-PAUSE-16447)')]
rows = []
for h, (t, f) in last.items():
    p = H[h]; m = P(p['mergedAt']); b = p['baseRefName']
    tag = []
    if b not in ('main', 'integration/ExampleOrg-agents'): tag.append('STACKED(' + b[:40] + ')')
    hl = held(p['number'], t, m)
    if hl: tag.append('HELD(' + ','.join(hl) + ')')
    if b == 'integration/ExampleOrg-agents':
        hf = [(k, (min(e_, m) - max(s_, t)).total_seconds() / 60) for s_, e_, k in HOLD_FILE if s_ <= m and e_ >= t]
        net = (m - t).total_seconds() / 60 - sum(o for _, o in hf)
        # a file hold explains the wait only when the wait outside it is under 60 min; else it stays a train delay
        if hf: tag.append('HELD-FILE(' + ','.join('%s %dm' % (k, o) for k, o in hf) + ')' + ('' if net < 60 else ' NET-%dm-TRAIN' % net))
    rows.append(((m - t).total_seconds() / 60, p['number'], b[:4], tag))
q = lambda xs: (round(statistics.median(xs)), sum(x < 60 for x in xs), len(xs))
clean = [r for r in rows if not r[3] or any('NET-' in x for x in r[3])]
print('all green->merge', q([r[0] for r in rows]), ' train-only (no STACKED/HELD)', q([r[0] for r in clean]))
print('over 60 by class:', {k: sum(1 for r in rows if r[0] >= 60 and ((r not in clean) == (k == 'marked'))) for k in ('marked', 'train')})
for r in sorted(rows, reverse=True)[:12]: print(round(r[0]), r[1], r[2], ' '.join(r[3]) if r not in clean else ('TRAIN ' + ' '.join(r[3])).strip())
