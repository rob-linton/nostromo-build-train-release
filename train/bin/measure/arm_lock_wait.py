#!/usr/bin/env python3
"""arm_lock_wait.py <hours>: how long the script checks (arms) ran against what their own scripts needed; the rest is waiting for the host-wide lock. Read only (A310)."""
import json,glob,os,re,time,heapq,collections,statistics as st,sys
H=float(sys.argv[1]) if len(sys.argv)>1 else 3.0; HA='/var/tmp/example-lane/arm_worker/'; now=time.time()
SER=("check-tests-lane.sh","check-vector-security-suites.sh","canary-sweep.sh","governance-safety-battery.sh","test-secrets-off-argv-s13y.sh","check-consumer-workspaces-test.sh")
R=[]; C=collections.defaultdict(collections.Counter); T=collections.defaultdict(list)
for f in glob.glob(HA+'l6-*-res-worker_b-par.json'):
    m=os.path.getmtime(f)
    if m<now-H*3600: continue
    try: d=json.load(open(f))
    except ValueError: continue
    p=re.search(r'l6-(\d+)-',f)[1]
    try: w=re.findall(r'SUMMARY ran=\d+ .*?wall=(\d+)s',open(HA+f'run-{p}-par.log',errors='replace').read())
    except OSError: continue
    if not w: continue
    d=[x for x in d if x.get('secs') is not None]; s=[x for x in d if any(k in x['key'] for k in SER)]; q=[0]*4
    for x in d:
        if x in s: C[x['key']][str(x['rc'])]+=1; T[x['key']].append(x['secs']); continue
        t=heapq.heappop(q); heapq.heappush(q,t+x['secs'])
    R.append((int(w[-1]),max(max(q),sum(x['secs'] for x in s)),sum(x['secs'] for x in s),p,time.strftime('%H:%M',time.localtime(m))))
print('arms',len(R),'| wall sum %.1f h, median %.0f s | needed %.1f h, median %.0f s | waiting for the lock %.1f h'%(sum(r[0] for r in R)/3600,st.median(r[0] for r in R),sum(r[1] for r in R)/3600,st.median(r[1] for r in R),sum(max(0,r[0]-r[1]) for r in R)/3600))
print('serial scripts\' own time %.1f h'%(sum(r[2] for r in R)/3600)); 
for k in C: print('%-70s'%k[-70:],dict(C[k]),'median %.0f s, sum %.2f h'%(st.median(T[k]),sum(T[k])/3600))
print('longest waits',[(r[3],r[4],r[0],round(r[1])) for r in sorted(R,key=lambda r:r[1]-r[0])[:10]])
