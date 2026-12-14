import json, statistics
from datetime import datetime
P = lambda s: datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ')
t = json.load(open('timeline.json')); cr = {p['number']: P(p['createdAt']) for p in json.load(open('created.json'))}
A, R, G = [], [], []
for n, v in t.items():
    n = int(n); m = P(v['mergedAt']); nodes = v['timelineItems']['nodes']
    reg = [P(x['createdAt']) for x in nodes if x['__typename'] == 'LabeledEvent' and x['label']['name'] == 'train2' and P(x['createdAt']) <= m]
    rdy = [P(x['createdAt']) for x in nodes if x['__typename'] == 'ReadyForReviewEvent' and P(x['createdAt']) <= m]
    ready = max(rdy) if rdy else cr[n]
    A.append((m - cr[n]).total_seconds() / 60); R.append((m - ready).total_seconds() / 60)
    if reg: G.append((n, round((m - cr[n]).total_seconds() / 60), round((m - ready).total_seconds() / 60)))
q = lambda xs: (round(statistics.median(xs)), sum(x < 60 for x in xs), len(xs))
print('ALL merged: open->merge median/under60/N', q(A), ' ready->merge', q(R))
print('train2 subset: open->merge', q([g[1] for g in G]), ' ready->merge', q([g[2] for g in G]))
