#!/usr/bin/env python3
r"""start_load_replay.py <from YYYY-MM-DDTHH:MM:SSZ> [mem.txt]: read-only. Does a row started at a high load5 run slower or
go red more often? The replay behind a pacing change (charge, start gap, load hold): the observer's bar of 13 Dec 2026 is
p90 duration within 10%, and reds and signal kills no higher, before any pacing trial.
From ~/train-v3/state.db: every ended worker_b row since <from>, banded by the per-minute load5 (host.sample) at its start
(<80, 80-90, >90). Prints all rows by band; then MATCHED groups (same row kind and same step-label set, rows in both <80
and 80-90, rc143 left out) with the per-group duration ratio and red share, and each high-load red beside its step set's red
share under 80 (a set red under 80 too is a real or inherited red, not load). A row is red when a step rc is not 0 or 143.
mem.txt (optional): worker_b's sysstat kbavail, lines "<day> <HH:MM:SS> <kbavail>", made with
  L6CMD='for d in 12 13; do S_TIME_DEF_TIME=UTC LC_ALL=C sar -r -f /var/log/sysstat/sa$d | awk -v d=$d "NR>2 && \$1 ~ /^[0-9][0-9]:/ && \$2 ~ /^[0-9]/ {print d, \$1, \$3}"; done' bash /var/tmp/example-lane/rr/rcmd-l6.sh x-2f > mem.txt
First run 13 Dec 2026 11:29Z (12 Dec 02:30Z on): matched 80-90 starts ran a median 1.21x longer; no load reds, no SIGKILL;
MemAvailable never under 23%. Charge and gap kept (observer's bar not met)."""
import sqlite3,json,bisect,statistics as st,collections,calendar,time,sys
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
T0=calendar.timegm(time.strptime(sys.argv[1][:19],'%Y-%m-%dT%H:%M:%S'))
S=[(t,json.loads(d)) for t,d in c.execute("select t,data from events where kind='host.sample' and subject='worker_b' and t>=? order by t",(T0-600,))]
ts=[t for t,_ in S]
def l5(t):
    i=bisect.bisect_right(ts,t)-1
    return S[i][1].get('load5') if i>=0 and t-ts[i]<180 else None
def band(x): return None if x is None else ('<80' if x<80 else '80-90' if x<=90 else '>90')
rows=[]
for tag,kind,sa,ea,secs,rc,steps in c.execute("select tag,kind,started_at,ended_at,secs,rc,steps from rows where host='worker_b' and state='ended' and started_at>=? and secs>0",(T0,)):
    try: s=json.loads(steps or '[]')
    except: s=[]
    b=band(l5(sa))
    if not b: continue
    labels=tuple(sorted(set(x[1] for x in s if isinstance(x,list) and len(x)>1)))
    red=any(isinstance(x,list) and x[0] not in (0,None) and x[0]!=143 for x in s)
    rows.append(dict(tag=tag,kind=kind,sa=sa,ea=ea,secs=secs,rc=rc,labels=labels,red=red,b=b,nsteps=len(s),t124=any(isinstance(x,list) and x[0]==124 for x in s)))
B=['<80','80-90','>90']
def q(v,p): v=sorted(v); return v[min(len(v)-1,int(p*len(v)))] if v else 0
print(f"rows ended on worker_b since 12 Dec 02:30Z with load5 at start: {len(rows)}")
print("band | rows | median min | p90 min | red share (a step rc not 0/143) | rc137 | rc143 | step timeout rc124")
for b in B:
    r=[x for x in rows if x['b']==b]
    if not r: continue
    print(f"{b:6s} | {len(r):5d} | {st.median(x['secs'] for x in r)/60:5.1f} | {q([x['secs'] for x in r],.9)/60:5.1f} | {100*sum(x['red'] for x in r)/len(r):4.1f}% | {sum(x['rc']==137 for x in r)} | {sum(x['rc']==143 for x in r)} ({100*sum(x['rc']==143 for x in r)/len(r):.1f}%) | {sum(x['t124'] for x in r)}")
# matched: same kind and same step-label set, with rows in both <80 and 80-90
g=collections.defaultdict(lambda: collections.defaultdict(list))
for x in rows:
    if x['labels'] and x['rc']!=143: g[(x['kind'],x['labels'])][x['b']].append(x)
pairs=[]; nlo=nhi=0; rlo=rhi=0
for k,d in g.items():
    if d['<80'] and d['80-90']:
        lo=[x['secs'] for x in d['<80']]; hi=[x['secs'] for x in d['80-90']]
        pairs.append((st.median(hi)/max(st.median(lo),1), len(lo), len(hi), k))
        nlo+=len(lo); nhi+=len(hi); rlo+=sum(x['red'] for x in d['<80']); rhi+=sum(x['red'] for x in d['80-90'])
print(f"\nMATCHED (same kind and step set, both bands, rc143 left out): {len(pairs)} groups, {nlo} rows <80, {nhi} rows 80-90")
if pairs:
    rat=[p[0] for p in pairs]; w=[p[0] for p in pairs for _ in range(p[2])]
    print(f"  duration ratio 80-90 / <80 per group: median {st.median(rat):.2f}, p90 {q(rat,.9):.2f}; weighted by 80-90 rows: median {st.median(w):.2f}")
    print(f"  red share in matched rows: <80 {100*rlo/nlo:.1f}%  80-90 {100*rhi/nhi:.1f}%")
    for p in sorted(pairs,key=lambda p:-p[2])[:8]: print(f"   {p[0]:.2f}x  n<80={p[1]} n80-90={p[2]}  {p[3][0]} {','.join(p[3][1])[:90]}")
# memory
if len(sys.argv) < 3: sys.exit(0)
mem=[l.split() for l in open(sys.argv[2]) if len(l.split()) == 3]
M=[]
for d,hm,kb in mem:
    t=calendar.timegm(time.strptime(time.strftime('%Y-%m-',time.gmtime(T0))+f'{d}T{hm}','%Y-%m-%dT%H:%M:%S')); 
    if t>=T0: M.append((t,int(kb)))
tot=194696048
def mband(t):
    v=[s['load5'] for tt,s in S if t-600<tt<=t]
    return max(v) if v else None
byb=collections.defaultdict(list)
for t,kb in M:
    mx=mband(t); b=band(mx)
    if b: byb[b].append(kb)
print("\nMEMORY (sysstat kbavail, 10-min points, banded by the highest load5 in each 10 min):")
for b in B:
    if byb[b]: print(f"  {b:6s} points {len(byb[b]):3d}: lowest MemAvailable {min(byb[b])/1048576:.0f} GiB ({100*min(byb[b])/tot:.0f}%), median {st.median(byb[b])/1048576:.0f} GiB")
lo=min(M,key=lambda x:x[1]); print(f"  lowest overall {lo[1]/1048576:.0f} GiB ({100*lo[1]/tot:.0f}%) at {time.strftime('%d %H:%MZ',time.gmtime(lo[0]))}; load5 max that 10 min {mband(lo[0])}")
print("time in each load5 band (minute samples):",dict(collections.Counter(band(s['load5']) for t,s in S if t>=T0)))
print("\nREDS in matched 80-90 rows, and the same step set's red share under 80:")
for k,d in g.items():
    if d['<80'] and d['80-90']:
        for x in d['80-90']:
            if x['red']:
                lo=d['<80']; print(f"  {x['tag']} {time.strftime('%d %H:%MZ',time.gmtime(x['sa']))} {x['secs']//60}m  same set <80: {sum(y['red'] for y in lo)}/{len(lo)} red")
