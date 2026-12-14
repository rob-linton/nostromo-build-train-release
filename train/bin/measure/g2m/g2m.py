import json, statistics, re
from datetime import datetime
P=lambda s: datetime.strptime(s,'%Y-%m-%dT%H:%M:%SZ')
H={p['headRefOid'][:8]:p for p in json.load(open('heads.json'))}
last={}
for l in open('rows.txt'):
    m=re.match(r'(\w{8}) (\S+) DETACHED-END rc=(\d+) utc=(\S+)',l)
    if not m: continue
    h,f,rc,t=m.groups(); p=H.get(h)
    if not p: continue
    t=P(t)
    if rc!='0' or t>P(p['mergedAt']): continue
    if h not in last or t>last[h][0]: last[h]=(t,f)
out=[]
for h,(t,f) in last.items():
    p=H[h]; out.append(((P(p['mergedAt'])-t).total_seconds()/60,p['number'],p['baseRefName'][:4],f))
out.sort()
v=[o[0] for o in out]
q=lambda xs:(round(statistics.median(xs)),sum(x<60 for x in xs),len(xs))
print('ALL green->merge median/under60/N',q(v))
for b in ('main','inte'): print(b,q([o[0] for o in out if o[2]==b]))
print('no rows at merged head on worker_b:',len(H)-len(last))
for o in out[-10:]: print(round(o[0]),o[1],o[2],o[3])
from datetime import timezone
F={l.split()[0]:datetime.fromtimestamp(int(l.split()[1]),timezone.utc).replace(tzinfo=None) for l in open('first.txt') if len(l.split())>=3 and l.split()[1].isdigit() and l.split()[1]!='0'}
a,b=[],[]
for h,(t,f) in last.items():
    if h in F and F[h]<=t: a.append((t-F[h]).total_seconds()/60); b.append((P(H[h]['mergedAt'])-F[h]).total_seconds()/60)
print('first-row->last-green',q(a)); print('first-row->merge',q(b))
