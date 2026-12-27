import os,re,sqlite3,time,statistics as st
D='/var/tmp/xo-handoff/'; N=set(os.listdir(D)); now=time.time()
db=sqlite3.connect('file:%s?mode=ro'%os.path.expanduser('~/train-v3/state.db'),uri=True)
rows={}
for s,q,a,l in db.execute("select sha8,queued_at,started_at,launched_at from rows"):
    t=min([x for x in (q,a,l) if isinstance(x,(int,float)) and x>1e9] or [0])
    if t: rows[s]=min(rows.get(s,9e18),t)
W={}
for n in N:
    if not n.endswith('.bundle') or re.search('NEVER|RED-|RED_|AFTER-44|DRAFT',n): continue
    m=re.search(r'([0-9a-f]{8,40})\.bundle$',n)
    if not m: continue
    t=os.path.getmtime(D+n); h=(now-t)/3600
    if h>24: continue
    sup=n+'.SUPERSEDED' in N or n+'.READY.SUPERSEDED' in N
    st_=rows.get(m[1][:8]); W.setdefault(int(h//2),[]).append((n,t,st_,sup))
print('window(h ago) bundles  before-row? median-wait p90 | never: superseded, alive')
for k in sorted(W):
    v=W[k]; w=sorted(max(0,(s-t)/60) for n,t,s,u in v if s); nv=[x for x in v if not x[2]]
    print(f"{k*2:2d}-{k*2+2:2d} {len(v):4d} {len(w):4d} {st.median(w) if w else -1:6.0f} {w[int(.9*(len(w)-1))] if w else -1:6.0f} sum {sum(w)/60:5.1f} h | {sum(x[3] for x in nv):3d} {sum(not x[3] for x in nv):3d}")
v=[x for x in W.get(0,[]) if not x[2] and not x[3]]
print('alive, no row, last 2 h:',len(v),'sum h',round(sum((now-t)/3600 for _,t,_,_ in v),1))
import collections
c=collections.Counter(); d=collections.defaultdict(list)
for k in (0,1,2):
    for n,t,s,u in W.get(k,[]):
        if s: d[n.split('-')[0]].append(max(0,(s-t)/60))
print({k:(len(x),round(st.median(x))) for k,x in sorted(d.items(),key=lambda z:-sum(z[1]))})
b=[max(0,(s-t)/60) for k in range(12) for n,t,s,u in W.get(k,[]) if s]
print('24h: n',len(b),'median',round(st.median(b)),'under 5:',sum(x<5 for x in b),'over 30:',sum(x>30 for x in b),'sum h',round(sum(b)/60))
